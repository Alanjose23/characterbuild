"""Writes eval/RESULTS.md from the latest real (non-fake) summary of each kind. Fake runs never appear as results."""
from __future__ import annotations

import csv
import json
from pathlib import Path

FF = "false_flag (y/n)"


def _f(x, spec: str = ".2f") -> str:
    return "n/a" if x is None else format(x, spec)


def _pct(x) -> str:
    return _f(x, ".0%")


def _latest(out) -> tuple[dict, set, set]:
    """Only Claude ("anthropic") runs are results; fake and open-model runs are noted, never shown as results."""
    real, fake, other = {}, set(), set()
    for p in sorted(Path(out).glob("*.summary.json")):  # names end in a timestamp, so later files win ties
        s = json.loads(p.read_text(encoding="utf-8"))
        if s.get("provider") == "fake":
            fake.add(s["kind"])
        elif s.get("provider") != "anthropic":
            other.add(s["kind"])
        elif s["kind"] not in real or s["date"] >= real[s["kind"]][0]["date"]:
            real[s["kind"]] = (s, p)
    return real, fake, other


def _fidelity(s, p) -> str:
    fmt = lambda d: f"archetype {_f(d['archetype'])}, reaction {_f(d['reaction'])}, overall {_f(d['overall'])}"
    return (f"before: {fmt(s['before'])}; after: {fmt(s['after'])}; mean revision rounds "
            f"{_f(s['mean_revision_rounds'])} (n={s['n_completed']}, {s['n_failed']} failed, "
            f"{s.get('n_skipped_budget', 0)} skipped by the budget cap)")


def _cost(s, p) -> str:
    c, t = s["cost_usd_per_outline"], s["seconds_per_outline"]
    return (f"${_f(c['mean'], '.3f')} mean, ${_f(c['median'], '.3f')} median; {_f(t['mean'], '.0f')} s mean, "
            f"{_f(t['median'], '.0f')} s median (n={s['n_completed']})")


def _originality(s, p) -> str:
    o = s["originality"]
    text = f"{_pct(o['flag_rate'])} of outlines flagged ({o['n_flagged']}/{s['n_completed']}); "
    if not o["famous_names_loaded"] or not o["reference_summaries_loaded"]:
        text += "NOTE: famous names or reference summaries were not loaded, so the check could not flag much; "
    review = Path(str(p).removesuffix(".summary.json") + ".originality-review.csv")
    if not o["n_flags"]:
        return text + "false flags: 0 (nothing was flagged)"
    if not review.exists():
        return text + f"false flags: needs the author's review ({review.name} is missing)"
    with open(review, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    marks = [r[FF].strip().lower() for r in rows]
    if not rows or any(m not in ("y", "n") for m in marks):
        done = sum(m in ("y", "n") for m in marks)
        return text + f"false flags: needs the author's review ({done}/{len(rows)} rows done in {review.name})"
    return text + f"false flags: {marks.count('y')} of {len(rows)} flags (author's review)"


def _bias(s, p) -> str:
    means = "; ".join(f"{role} = {v['model']}: {_f(v['overall'])} (n={v['n']})" for role, v in s["mean"].items())
    gaps = "; ".join(f"{k.replace('_', ' ')}: {_f(v['overall'], '+.3f')} (n={v['n_paired']})"
                     for k, v in s["gaps"].items())
    swapped = s.get("n_rows_with_substituted_model")
    warn = f" In {swapped} outlines a fallback model answered some calls, so the tiers weren't all as named." \
        if swapped else ""
    return f"mean overall fidelity, {means}. Gaps, {gaps}. A finding to report, not a verdict.{warn}"


def _hand(s, p) -> str:
    return "; ".join(f"{t}: {_pct(s[t]['percent_agreement'])} agreement, kappa {_f(s[t]['cohen_kappa'])} "
                     f"(n={s[t]['n']})" for t in ("character", "encounter") if t in s)


def _diversity(s, p) -> str:
    side = lambda d: (f"distinct-1 {_f(d['distinct_1'])}, distinct-2 {_f(d['distinct_2'])}, mean pairwise distance "
                      f"{_f(d['mean_pairwise_distance'])} (n={d['n']}, {_f(d['mean_words_per_outline'], '.0f')} "
                      f"words/outline)")
    return f"Forge: {side(s['forge'])}; baseline: {side(s['baseline'])}. Distance uses the TF-IDF stand-in."


def _ab(s, p) -> str:
    per = ", ".join(f"{j} {_pct(v['forge_win_rate'])} (n={v['n']})" for j, v in s["per_judge"].items())
    return f"Forge win rate {_pct(s['forge_win_rate'])} over {s['n_judged']} judgments (ties = half); {per}"


ROWS = [
    ("Fidelity", "fidelity", "Random specs through generate, check, revise", _fidelity),
    ("Self-agreement bias", "bias", "Same outlines scored by the generator's model, another Claude tier, "
                                    "optionally an open model", _bias),
    ("Hand check", "hand", "Author's labels vs the analyzer (percent agreement, Cohen's kappa)", _hand),
    ("Diversity", "diversity", "Outlines from one spec: distinct-n and mean pairwise distance (TF-IDF stand-in, not "
                               "a neural embedding) vs a plain-prompt baseline", _diversity),
    ("Quality", "ab", "Blind A/B, Forge vs one plain prompt, judged by the author and two friends", _ab),
    ("Originality", "fidelity", "Share of outlines flagged; false flags from the author's review", _originality),
    ("Cost", "fidelity", "Per outline, including checking and revision", _cost),
]

NOTES = """
Generated by `uv run python -m eval.run table`. Do not edit by hand: every number comes from a summary file in
the results folder. Only real-provider runs appear; fake-provider smoke tests are never shown as results.

- Originality false flags need the author: open the `*.originality-review.csv` written next to the latest fidelity
  run, read each flagged outline (`final_outline` of row `outline_i` in the matching `.jsonl`) and write y or n in
  `false_flag (y/n)`. The table counts false flags only once every row is filled.
- {threshold_note}
"""


def _threshold_note() -> str:
    from forge.originality import threshold
    t, calibrated, reviewed = threshold()
    if not calibrated:
        return "The plot-similarity threshold is uncalibrated; treat plot flags as rough."
    return (f"The plot-similarity threshold ({t:.4f}) was calibrated on near-copies "
            + ("reviewed by a person." if reviewed else "written by an AI agent that no person has reviewed yet "
               "(DECISIONS D-020); treat plot flags as a first pass."))


def table(out: str = "eval/results", md: str = "eval/RESULTS.md") -> dict:
    """Write RESULTS.md from the latest real summary of each kind ("not run yet" otherwise)."""
    real, fake, other = _latest(out)
    lines = ["# Archetype Forge evaluation results", "", "| What | How | Result | Source |", "|---|---|---|---|"]
    results = {}
    for what, kind, how, fmt in ROWS:
        if kind in real:
            s, p = real[kind]
            result, source = fmt(s, p), f"`{p.name}` ({s['provider']}, {s['date']})"
        else:
            result, source = ("not run yet with Claude (only an open-model run, see eval/OPEN_MODEL_RUNS.md)"
                              if kind in other else "not run yet (only a fake smoke test)" if kind in fake
                              else "not run yet"), ""
        results[what] = result
        lines.append(f"| {what} | {how} | {result} | {source} |")
    Path(md).parent.mkdir(parents=True, exist_ok=True)
    Path(md).write_text("\n".join(lines) + "\n" + NOTES.format(threshold_note=_threshold_note()), encoding="utf-8")
    return {"file": md, "rows": results}
