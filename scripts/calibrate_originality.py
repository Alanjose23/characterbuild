"""Calibrate the originality threshold (spec 5.6: flag anything above a threshold calibrated on 20 known near-copies).

Reads forge/data/calibration/near_copies.jsonl, one JSON object per line:
  {"text": "...", "label": "near_copy" | "original", "of": "<reference title or empty>"}
Scores each text with forge.originality.nearest (top similarity), picks the cut that maximises F1 (ties go to
the higher one), puts the threshold halfway into the gap below that cut (same in-sample result, more margin
for unseen near-copies), and writes forge/data/originality_threshold.json.
Refuses to write with fewer than MIN_NEAR_COPIES near-copies or no originals.

Usage: uv run python scripts/calibrate_originality.py [--input FILE] [--out FILE]
         [--provenance "who wrote the set, when"] [--reviewed-by-human]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # `python scripts/...` puts scripts/ first on the path, not the repo root
DATA = ROOT / "forge" / "data"
MIN_NEAR_COPIES = 20


def pick_threshold(scored: list[tuple[float, bool]]) -> dict:
    """scored = [(top similarity, is_near_copy)]. Flag = similarity >= threshold. Max F1, ties -> higher threshold."""
    positives = sum(1 for _, y in scored if y)
    best = None
    for t in sorted({s for s, _ in scored}):
        tp = sum(1 for s, y in scored if y and s >= t)
        fp = sum(1 for s, y in scored if not y and s >= t)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / positives if positives else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        if best is None or f1 >= best["f1"]:  # ascending t, so >= keeps the higher threshold on ties
            best = {"threshold": t, "precision": precision, "recall": recall, "f1": f1}
    if best is None:
        raise ValueError("nothing to calibrate on")
    below = max((s for s, _ in scored if s < best["threshold"]), default=None)
    if below is not None:  # no score lies in the gap, so precision/recall stay the same
        best["threshold"] = (best["threshold"] + below) / 2
    return best


def load(path: Path) -> list[dict]:
    items = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        item = json.loads(line)
        if item.get("label") not in ("near_copy", "original") or not str(item.get("text", "")).strip():
            raise ValueError(f"{path}:{n}: need non-empty 'text' and label 'near_copy' or 'original'")
        items.append(item)
    return items


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--input", type=Path, default=DATA / "calibration" / "near_copies.jsonl")
    ap.add_argument("--out", type=Path, default=DATA / "originality_threshold.json")
    ap.add_argument("--provenance", default="", help="who wrote the calibration set, and when")
    ap.add_argument("--reviewed-by-human", action="store_true", help="a person has checked every item")
    args = ap.parse_args()
    if not args.input.is_file():
        print(f"no calibration file at {args.input}; see forge/data/calibration/README.md", file=sys.stderr)
        return 2
    try:
        items = load(args.input)
    except ValueError as e:  # json.JSONDecodeError is a ValueError
        print(f"bad calibration file: {e}", file=sys.stderr)
        return 2
    n_near = sum(1 for i in items if i["label"] == "near_copy")
    n_orig = len(items) - n_near
    if n_near < MIN_NEAR_COPIES or n_orig == 0:
        print(f"refusing to calibrate: need at least {MIN_NEAR_COPIES} near-copies and some originals, "
              f"have {n_near} near-copies and {n_orig} originals. See forge/data/calibration/README.md", file=sys.stderr)
        return 2
    if n_orig < MIN_NEAR_COPIES:
        print(f"warning: only {n_orig} originals; {MIN_NEAR_COPIES} are recommended", file=sys.stderr)

    from forge.originality import nearest  # lazy: it loads the reference corpus

    scored, rows = [], []
    for item in items:
        hits = nearest(item["text"], k=3)
        top = max(hits, key=lambda h: h.similarity) if hits else None
        sim = float(top.similarity) if top else 0.0
        scored.append((sim, item["label"] == "near_copy"))
        rows.append((item["label"], item.get("of", "") or "", top.title if top else "", sim))
    best = pick_threshold(scored)

    print(f"{'label':<10} {'sim':>6} {'flag':<4} {'of':<32} nearest")
    for label, of, title, sim in sorted(rows, key=lambda r: -r[3]):
        print(f"{label:<10} {sim:6.3f} {'yes' if sim >= best['threshold'] else 'no':<4} {of[:32]:<32} {title}")
    print(f"\nthreshold={best['threshold']:.4f} precision={best['precision']:.3f} recall={best['recall']:.3f} f1={best['f1']:.3f}")

    out = {
        "threshold": best["threshold"],  # unrounded: rounding up would unflag the item that set it
        "calibrated": True,
        "n_near_copies": n_near,
        "n_originals": n_orig,
        "precision": round(best["precision"], 4),
        "recall": round(best["recall"], 4),
        "calibrated_on": date.today().isoformat(),
        "provenance": args.provenance,
        "reviewed_by_human": args.reviewed_by_human,
        "input_sha256": hashlib.sha256(args.input.read_bytes()).hexdigest(),
    }
    args.out.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
