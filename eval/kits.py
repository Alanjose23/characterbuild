"""Kits the author fills in by hand (blind A/B judging, hand labels) and the scoring that reads them back."""
from __future__ import annotations

import csv
import json
import random
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import fmean

from core.analyzer import analyze
from core.llm import ANALYZER_MODEL
from core.taxonomy import ARCHETYPES, REACTIONS
from eval import baseline
from eval.harness import make_provider, meta, run_items, tally, write
from eval.metrics import cohen_kappa
from eval.specs import random_specs
from forge import pipeline
from forge.models import Outline

OUT = "eval/results"
JUDGES = ("author", "friend1", "friend2")
WIN = "winner(A/B/tie)"
AB_INSTRUCTIONS = ("Read both outlines. Which one would you rather develop into a story? Write A, B or tie in the "
                   "winner column of scores.csv, plus any notes. Do not open KEY.json.")


def _fresh(kit, key_file: str) -> Path:
    kit = Path(kit)
    if (kit / key_file).exists():  # checked before any spend, so filled sheets are never overwritten
        raise SystemExit(f"{kit} already holds a kit ({key_file}). Move it away first.")
    kit.mkdir(parents=True, exist_ok=True)
    return kit


def _read_filled(path: Path, col: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if (r.get(col) or "").strip()]


def _kit_meta(m: dict, kind: str) -> dict:
    """The kit's provenance (provider, models, seed...) carried over to its score summary."""
    keep = ("provider", "generator_model", "analyzer_model", "prompt_version", "analyzer_prompt_version", "seed", "n",
            "baseline_prompt_version")
    return {**{k: m[k] for k in keep if k in m}, "kind": kind, "kit_date": m["date"],
            "date": datetime.now().isoformat(timespec="seconds")}


# ---- blind A/B: Forge pipeline vs the plain prompt ----

def render(o: Outline) -> str:
    """The same neutral rendering for both sides: no tags, sheets, scores or model names, so judges stay blind."""
    return "\n".join([f"**{o.title}**", "", o.logline, "", "Characters: " + ", ".join(c.name for c in o.cast), "",
                      *(f"{b.n}. {b.summary}" for b in o.beats)])


def _ab_one(spec, p) -> dict:
    draft = pipeline.generate(spec, p)
    forge, _, _ = pipeline.revise(draft, pipeline.check(draft, p), p)
    return {"forge": forge, "baseline": baseline.generate(spec, p)}


def ab_kit(n: int = 20, seed: int = 3, provider: str = "anthropic", out: str = OUT, kit: str = "eval/ab",
           max_usd: float = 10.0, workers: int = 4) -> dict:
    """Write blind A/B pairs (Forge vs plain prompt), KEY.json and scores.csv for three judges."""
    kit_dir = _fresh(kit, "KEY.json")
    specs = random_specs(n, seed)
    rows, budget = run_items(specs, _ab_one, make_provider(provider), max_usd, workers)
    sides = random.Random(f"ab-sides-{seed}")  # own stream: side order must not correlate with spec content
    m = meta("ab-kit", provider, n, seed, baseline_prompt_version=baseline.PROMPT_VERSION)
    pairs = {}
    for r in rows:
        forge_side = sides.choice("AB")  # drawn for every spec, so a failed pair doesn't shift the others
        if r["status"] != "ok":
            continue
        pid = f"pair-{r['i'] + 1:02d}"
        a, b = (r["forge"], r["baseline"]) if forge_side == "A" else (r["baseline"], r["forge"])
        (kit_dir / f"{pid}.md").write_text(f"# {pid}\n\n{AB_INSTRUCTIONS}\n\n## Outline A\n\n{render(a)}\n\n"
                                           f"## Outline B\n\n{render(b)}\n", encoding="utf-8")
        pairs[pid] = {"forge": forge_side, "spec": specs[r["i"]].model_dump(mode="json"),
                      "forge_outline": r["forge"].model_dump(mode="json"),
                      "baseline_outline": r["baseline"].model_dump(mode="json")}
    (kit_dir / "KEY.json").write_text(json.dumps({"note": "Judges: do not open this file.", **m, "pairs": pairs},
                                                 indent=1), encoding="utf-8")
    with open(kit_dir / "scores.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([["pair", "judge", WIN, "notes"], *[[pid, j, "", ""] for j in JUDGES for pid in pairs]])
    summary = {**tally(rows, budget), "kit": str(kit_dir), "n_pairs": len(pairs)}
    return write(out, m, summary)


def ab_score(kit: str = "eval/ab", out: str = OUT) -> dict:
    """Forge win rate (ties count half) from the filled scores.csv, per judge and overall."""
    kit_dir = Path(kit)
    key = json.loads((kit_dir / "KEY.json").read_text(encoding="utf-8"))
    filled = _read_filled(kit_dir / "scores.csv", WIN)
    if not filled:
        raise SystemExit(f"{kit_dir / 'scores.csv'} has no winners filled in yet; nothing to score.")
    points = defaultdict(list)
    for r in filled:
        w = r[WIN].strip().upper()
        if w not in ("A", "B", "TIE") or r["pair"] not in key["pairs"]:
            raise SystemExit(f"scores.csv: can't read the row for pair {r['pair']!r}, judge {r['judge']!r}: {w!r}")
        points[r["judge"].strip()].append(0.5 if w == "TIE" else float(w == key["pairs"][r["pair"]]["forge"]))
    every = [x for v in points.values() for x in v]
    summary = {"forge_win_rate": round(fmean(every), 4), "n_judged": len(every), "ties_count_as": 0.5,
               "per_judge": {j: {"forge_win_rate": round(fmean(v), 4), "n": len(v)} for j, v in points.items()}}
    return write(out, _kit_meta(key, "ab"), summary)


# ---- hand check: the author's labels vs the analyzer ----

def _norm(label: str) -> str:
    return label.strip().casefold().replace(" ", "_").replace("-", "_")


_ALIASES = {_norm(x["label"]): x["id"] for x in ARCHETYPES + REACTIONS}  # e.g. "Divine Child" -> "child"
ALLOWED = {"character": {a["id"] for a in ARCHETYPES} | {"none"}, "encounter": {r["id"] for r in REACTIONS} | {"none"}}


def _analyzer_labels(o: Outline, analysis) -> dict:
    names = {c.id: c.name for c in o.cast}
    planned = {e.order: names[e.character_id] for e in o.arc.encounters}
    enc = {}
    for b in o.beats:
        if b.encounter_order is None:
            continue
        here = [e for e in analysis.encounters if e.beat_n == b.n]
        # prefer the encounter with the planned character when a beat holds more than one
        match = next((e for e in here if pipeline.same_person(planned[b.encounter_order], e.figure_name)),
                     here[0] if here else None)
        enc[str(b.n)] = match.reaction if match else "none"
    # same name matching as the pipeline, so the hand check measures the analyzer the app actually uses
    return {"character": {c.name: pipeline.detected_archetype(c.name, analysis) or "none" for c in o.cast},
            "encounter": enc}


def _hand_one(spec, p) -> dict:
    o = pipeline.generate(spec, p)
    hero = next(c for c in o.cast if c.id == o.arc.hero_id)
    analysis, _ = analyze(pipeline.outline_text(o), hero_name=hero.name, provider=p, model=ANALYZER_MODEL)
    return {"outline": o, "analysis": analysis}


def _label_help() -> str:
    vocab = lambda xs: "\n".join(f"- {x['id']}: {x['summary']}" for x in xs)
    return ("# Hand labels\n\nFill the `your_label` column of labels.csv WITHOUT opening analyzer.json.\n\n"
            "- character rows: the archetype this character most clearly plays in outline-XX.md.\n"
            "- encounter rows: how the hero reacts in that beat (judge what the hero does).\n\n"
            "Use one id below, or `none` if nothing is clear. Leave a row empty to skip it.\n\n"
            f"## Archetypes\n{vocab(ARCHETYPES)}\n\n## Reactions\n{vocab(REACTIONS)}\n")


def hand_kit(n: int = 20, seed: int = 4, provider: str = "anthropic", out: str = OUT, kit: str = "eval/hand",
             max_usd: float = 10.0, workers: int = 4) -> dict:
    """Generate + analyze outlines; write outline-XX.md, labels.csv for the author, and analyzer.json (hidden)."""
    kit_dir = _fresh(kit, "analyzer.json")
    rows, budget = run_items(random_specs(n, seed), _hand_one, make_provider(provider), max_usd, workers)
    m = meta("hand-kit", provider, n, seed)
    labels, raw, sheet = {}, {}, [["outline", "item_type", "item", "your_label"]]
    for r in [r for r in rows if r["status"] == "ok"]:
        oid, o = f"outline-{r['i'] + 1:02d}", r["outline"]
        (kit_dir / f"{oid}.md").write_text(pipeline.outline_text(o) + "\n", encoding="utf-8")
        labels[oid] = _analyzer_labels(o, r["analysis"])
        raw[oid] = {"outline": o.model_dump(mode="json"), "analysis": r["analysis"].model_dump(mode="json")}
        sheet += [[oid, t, item, ""] for t in ("character", "encounter") for item in labels[oid][t]]
    (kit_dir / "analyzer.json").write_text(json.dumps({"note": "Do not open until labels.csv is filled.", **m,
                                                       "labels": labels, "raw": raw}, indent=1), encoding="utf-8")
    with open(kit_dir / "labels.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(sheet)
    (kit_dir / "HOW-TO-LABEL.md").write_text(_label_help(), encoding="utf-8")
    summary = {**tally(rows, budget), "kit": str(kit_dir), "n_outlines": len(labels), "n_items": len(sheet) - 1}
    return write(out, m, summary)


def hand_score(kit: str = "eval/hand", out: str = OUT) -> dict:
    """Percent agreement and Cohen's kappa between the author's labels and the analyzer, per item type."""
    kit_dir = Path(kit)
    an = json.loads((kit_dir / "analyzer.json").read_text(encoding="utf-8"))
    filled = _read_filled(kit_dir / "labels.csv", "your_label")
    if not filled:
        raise SystemExit(f"{kit_dir / 'labels.csv'} has no labels filled in yet; nothing to score.")
    pairs = defaultdict(lambda: ([], []))
    for r in filled:
        t, mine = r["item_type"], _norm(r["your_label"])
        mine = _ALIASES.get(mine, mine)
        theirs = an["labels"].get(r["outline"], {}).get(t, {}).get(r["item"])
        if theirs is None or mine not in ALLOWED[t]:
            raise SystemExit(f"labels.csv: can't use {r['your_label']!r} for {r['outline']} {t} {r['item']!r}. "
                             f"Allowed: {', '.join(sorted(ALLOWED.get(t, [])))}")
        pairs[t][0].append(mine)
        pairs[t][1].append(theirs)
    summary = {}
    for t, (mine, theirs) in pairs.items():
        k = cohen_kappa(mine, theirs)
        summary[t] = {"n": len(mine), "percent_agreement": round(sum(a == b for a, b in zip(mine, theirs)) / len(mine), 4),
                      "cohen_kappa": round(k, 4) if k is not None else None}
    return write(out, _kit_meta(an, "hand"), summary)
