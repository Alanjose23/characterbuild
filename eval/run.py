"""Eval CLI: uv run python -m eval.run <command> [options]. See eval/README.md."""
from __future__ import annotations

import argparse
import csv
import inspect
import json
import sys
from pathlib import Path
from statistics import fmean

from core.llm import ANALYZER_MODEL, GENERATOR_MODEL, LLMError
from eval import baseline, kits, table
from eval.harness import make_provider, meta, run_items, tally, write
from eval.metrics import distinct_n, mean_pairwise_distance, stats
from eval.specs import FIXED_SEED, fixed_spec, random_specs
from forge import originality, pipeline
from forge.models import FidelityReport, Outline
from forge.originality import check_originality, famous_names

OUT = "eval/results"
REVIEW_COLS = ["outline_i", "kind", "detail", "false_flag (y/n)"]


def _scores(r: FidelityReport) -> dict:
    return {"archetype": r.archetype_fidelity, "reaction": r.reaction_fidelity, "overall": r.fidelity_score,
            "label_leaks": len(r.label_leaks), "dropped_evidence": r.dropped_evidence}


def _means(dicts: list[dict]) -> dict:
    out = {k: round(fmean(d[k] for d in dicts), 4) if dicts else None for k in ("archetype", "reaction", "overall")}
    for k in ("label_leaks", "dropped_evidence"):  # mean per outline; absent in runs from before D-021
        if dicts and all(k in d for d in dicts):
            out[k] = round(fmean(d[k] for d in dicts), 2)
    return out


def _fidelity_one(spec, p) -> dict:
    outline = pipeline.generate(spec, p, GENERATOR_MODEL)
    before = pipeline.check(outline, p, ANALYZER_MODEL)
    final, after, rounds = pipeline.revise(outline, before, p, GENERATOR_MODEL, ANALYZER_MODEL)
    return {"spec": spec.model_dump(mode="json"), "before": _scores(before), "after": _scores(after),
            "revision_rounds": len(rounds), "rounds": rounds,
            "originality": check_originality(final).model_dump(mode="json"),
            "final_outline": final.model_dump(mode="json")}


def _flags(row: dict) -> list[list]:
    o = row["originality"]
    flags = [[row["i"], "name", f"{c['name']} matches famous {c['famous_as']}"] for c in o["name_collisions"]]
    return flags + [[row["i"], "plot", f"{w['similarity']:.0%} similar to {w['title']}"]
                    for w in o["nearest_known_works"] if w["similarity"] >= o["threshold"]]


def fidelity(n: int = 50, seed: int = 1, provider: str = "anthropic", out: str = OUT, max_usd: float = 10.0,
             workers: int = 4) -> dict:
    """Generate -> check -> revise random specs; fidelity before/after, cost, originality flags."""
    rows, budget = run_items(random_specs(n, seed), _fidelity_one, make_provider(provider), max_usd, workers)
    ok = [r for r in rows if r["status"] == "ok"]
    flags = [f for r in ok for f in _flags(r)]
    n_flagged = sum(r["originality"]["flagged"] for r in ok)
    summary = {
        **tally(rows, budget),
        "before": _means([r["before"] for r in ok]), "after": _means([r["after"] for r in ok]),
        "mean_revision_rounds": round(fmean(r["revision_rounds"] for r in ok), 3) if ok else None,
        "cost_usd_per_outline": stats([r["usd"] for r in ok]),
        "seconds_per_outline": stats([r["seconds"] for r in ok]),
        "originality": {"n_flagged": n_flagged, "flag_rate": round(n_flagged / len(ok), 4) if ok else None,
                        "n_flags": len(flags), "famous_names_loaded": len(famous_names()),
                        "reference_summaries_loaded": bool(originality._index()[0])},
        "note": "after = the best of the first draft and up to 2 revision rounds (pipeline.revise keeps the best), "
                "so after >= before by construction; cost and seconds cover generation, checking and revision.",
    }
    result = write(out, meta("fidelity", provider, n, seed), summary, rows)
    review = result["file"].removesuffix(".summary.json") + ".originality-review.csv"
    with open(review, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([REVIEW_COLS, *[[*fl, ""] for fl in flags]])
    return result


def _bias_one(spec, p, analyzers: dict) -> dict:
    outline = pipeline.generate(spec, p, GENERATOR_MODEL)
    scores = {}
    for role, model in analyzers.items():
        try:
            scores[role] = _scores(pipeline.check(outline, p, model))
        except LLMError as e:  # one analyzer failing (often the open model) must not drop the others' scores
            scores[role] = {"error": str(e)}
    return {"title": outline.title, "scores": scores}


def bias(n: int = 20, seed: int = 2, provider: str = "anthropic", out: str = OUT, max_usd: float = 10.0,
         workers: int = 4, open_model: str | None = None) -> dict:
    """Score the same outlines with the generator's own model, another Claude tier and an optional open model."""
    analyzers = {"self": GENERATOR_MODEL, "other": ANALYZER_MODEL, **({"open": open_model} if open_model else {})}
    rows, budget = run_items(random_specs(n, seed), lambda s, p: _bias_one(s, p, analyzers),
                             make_provider(provider), max_usd, workers)
    ok = [r for r in rows if r["status"] == "ok"]
    scored = lambda role: [r for r in ok if "overall" in r["scores"][role]]
    means = {role: {"model": model, "n": len(scored(role)), **_means([r["scores"][role] for r in scored(role)])}
             for role, model in analyzers.items()}
    gaps, finding = {}, []
    for other in [a for a in analyzers if a != "self"]:
        both = [r for r in ok if "overall" in r["scores"]["self"] and "overall" in r["scores"][other]]
        gap = {k: round(fmean(r["scores"]["self"][k] - r["scores"][other][k] for r in both), 4) if both else None
               for k in ("archetype", "reaction", "overall")}
        gaps[f"self_minus_{other}"] = {"n_paired": len(both), **gap}
        if both:
            finding.append(f"On {len(both)} outlines scored by both, {analyzers['self']} (the generator's own model) "
                           f"gave a mean overall fidelity {gap['overall']:+.3f} relative to {analyzers[other]}.")
    finding.append("A positive gap is consistent with self-agreement bias, a gap near zero shows no sign of it; at "
                   "this sample size it is a measured difference to report, not a verdict.")
    if GENERATOR_MODEL == ANALYZER_MODEL:
        finding.append("The generator and analyzer models are the same here, so 'self' and 'other' coincide.")
    summary = {**tally(rows, budget), "analyzers": analyzers, "mean": means, "gaps": gaps, "finding": " ".join(finding),
               "per_outline": [{"i": r["i"], **{k: v.get("overall") for k, v in r["scores"].items()}} for r in ok]}
    return write(out, meta("bias", provider, n, seed, open_model=open_model), summary, rows)


def _diversity_one(item, p) -> dict:
    system, spec = item
    o = pipeline.generate(spec, p) if system == "forge" else baseline.generate(spec, p)
    return {"system": system, "outline": o.model_dump(mode="json")}


def diversity(n: int = 10, provider: str = "anthropic", out: str = OUT, max_usd: float = 10.0,
              workers: int = 4) -> dict:
    """n Forge drafts and n plain-prompt drafts from one fixed spec: distinct-n and mean pairwise distance."""
    spec = fixed_spec()
    items = [("forge", spec)] * n + [("baseline", spec)] * n
    rows, budget = run_items(items, _diversity_one, make_provider(provider), max_usd, workers)
    result = {}
    for system in ("forge", "baseline"):
        outs = [r["outline"] for r in rows if r["status"] == "ok" and r["system"] == system]
        beats = [b["summary"] for o in outs for b in o["beats"]]
        texts = [" ".join(b["summary"] for b in o["beats"]) for o in outs]
        dist = mean_pairwise_distance(texts)
        result[system] = {"n": len(outs), "distinct_1": round(distinct_n(beats, 1), 4),
                          "distinct_2": round(distinct_n(beats, 2), 4),
                          "mean_pairwise_distance": round(dist, 4) if dist is not None else None,
                          "mean_words_per_outline": round(fmean(len(t.split()) for t in texts), 1) if texts else None}
    summary = {**tally(rows, budget), **result, "spec": spec.model_dump(mode="json"),
               "embedding": "TF-IDF word+bigram stand-in (forge.originality.vectorize), NOT a neural embedding",
               "note": "Forge side = generate() drafts (no check/revise). distinct-n falls as text gets longer, so "
                       "compare it alongside mean_words_per_outline."}
    return write(out, meta("diversity", provider, n, FIXED_SEED, baseline_prompt_version=baseline.PROMPT_VERSION),
                 summary, rows)


def recheck(source: str = "", provider: str = "anthropic", out: str = OUT, max_usd: float = 10.0,
            workers: int = 4) -> dict:
    """Re-run the CURRENT analyzer on the final outlines saved in a fidelity .jsonl (no generation, no revision)."""
    if not source:
        raise SystemExit("--source <fidelity-*.jsonl> is required")
    saved = [json.loads(line) for line in Path(source).read_text(encoding="utf-8").splitlines() if line.strip()]
    saved = [r for r in saved if r.get("status") == "ok"]
    items = [(r["i"], Outline.model_validate(r["final_outline"]), r["after"]) for r in saved]
    rows, budget = run_items(items, lambda it, p: {"source_i": it[0], "saved": it[2],
                                                   "now": _scores(pipeline.check(it[1], p, ANALYZER_MODEL))},
                             make_provider(provider), max_usd, workers)
    ok = [r for r in rows if r["status"] == "ok"]
    summary = {**tally(rows, budget), "source": source, "saved": _means([r["saved"] for r in ok]),
               "now": _means([r["now"] for r in ok]),
               "note": "same outlines, scored by the analyzer saved in the source run vs. the current one"}
    return write(out, meta("recheck", provider, len(items), None), summary, rows)


COMMANDS = {"fidelity": fidelity, "recheck": recheck, "bias": bias, "diversity": diversity, "ab-kit": kits.ab_kit,
            "ab-score": kits.ab_score, "hand-kit": kits.hand_kit, "hand-score": kits.hand_score, "table": table.table}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m eval.run", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in COMMANDS.items():  # options come straight from each command's signature and defaults
        p = sub.add_parser(name, help=fn.__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
        for k, prm in inspect.signature(fn).parameters.items():
            extra = {"choices": ["fake", "anthropic", "ollama"]} if k == "provider" else {}
            p.add_argument("--" + k.replace("_", "-"), default=prm.default,
                           type=str if prm.default is None else type(prm.default), **extra)
    args = vars(ap.parse_args(argv))
    result = COMMANDS[args.pop("cmd")](**args)
    json.dump(result, sys.stdout, indent=1)
    print()


if __name__ == "__main__":
    main()
