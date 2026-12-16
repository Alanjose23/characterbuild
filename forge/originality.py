"""Originality check (section 5, step 6): famous-name collisions, then similarity to known plot summaries.

shortcut: similarity uses TF-IDF word/bigram cosine, not neural embeddings (no embedding service is approved
yet, see DECISIONS.md D-006). Swap `vectorize` for a real embedding model and re-run calibration.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from forge.models import KnownWork, NameCollision, OriginalityReport, Outline

DATA = Path(__file__).parent / "data"
DEFAULT_THRESHOLD = 0.35  # uncalibrated placeholder until scripts/calibrate_originality.py runs on real data
STOP = set("""a an and are as at be been but by for from had has have he her his i in into is it its of on or
she that the their them they this to was were will with who whom what when where which while not no so than
then there these those our we you your after before over under again only own same up down out off very can
""".split())


def _tokens(text: str) -> list[str]:
    words = [w for w in re.findall(r"[a-z']+", text.lower()) if w not in STOP and len(w) > 2]
    return words + [f"{a}_{b}" for a, b in zip(words, words[1:])]


@lru_cache(maxsize=1)
def famous_names() -> dict[str, str]:
    path = DATA / "famous_names.txt"
    if not path.exists():
        return {}
    lines = [l.strip() for l in path.read_text(encoding="utf-8").splitlines()]
    return {" ".join(l.split()).casefold(): l for l in lines if l and not l.startswith("#")}


@lru_cache(maxsize=1)
def _index():
    path = DATA / "reference_summaries.json"
    works = json.loads(path.read_text(encoding="utf-8"))["works"] if path.exists() else []
    docs = [Counter(_tokens(w["summary"])) for w in works]
    df = Counter(t for d in docs for t in d)
    idf = {t: math.log((1 + len(docs)) / (1 + n)) + 1 for t, n in df.items()}
    return works, [_weigh(d, idf) for d in docs], idf


def _weigh(counts: Counter, idf: dict) -> dict:
    v = {t: (1 + math.log(c)) * idf.get(t, 1.0) for t, c in counts.items()}
    norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
    return {t: x / norm for t, x in v.items()}


def vectorize(text: str) -> dict:
    return _weigh(Counter(_tokens(text)), _index()[2])


def cosine(a: dict, b: dict) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b.get(t, 0.0) for t, x in a.items())


def nearest(text: str, k: int = 3) -> list[KnownWork]:
    works, vecs, _ = _index()
    q = vectorize(text)
    scored = sorted(((cosine(q, v), w) for v, w in zip(vecs, works)), key=lambda x: -x[0])[:k]
    return [KnownWork(title=w["title"], similarity=round(s, 4), source_url=w.get("url", "")) for s, w in scored]


def threshold() -> tuple[float, bool, bool]:
    """(threshold, calibrated, reviewed_by_human)."""
    path = DATA / "originality_threshold.json"
    if path.exists():
        t = json.loads(path.read_text(encoding="utf-8"))
        return float(t["threshold"]), bool(t.get("calibrated")), bool(t.get("reviewed_by_human"))
    return DEFAULT_THRESHOLD, False, False


def plot_text(outline: Outline) -> str:
    return " ".join([outline.logline, *(b.summary for b in outline.beats)])


def check_originality(outline: Outline) -> OriginalityReport:
    famous = famous_names()
    collisions = [NameCollision(character_id=c.id, name=c.name, famous_as=famous[key])
                  for c in outline.cast if (key := " ".join(c.name.split()).casefold()) in famous]
    near = nearest(plot_text(outline))
    t, calibrated, reviewed = threshold()
    over = [w for w in near if w.similarity >= t]
    explanations = [f"'{c.name}' is the name of a famous character ({c.famous_as}). Pick a new name."
                    for c in collisions]
    explanations += [f"The plot is {w.similarity:.0%} similar to the summary of {w.title}, at or above the "
                     f"{t:.0%} line. Compare them and change what is borrowed." for w in over]
    if not near:
        explanations.append("No reference plot summaries are loaded, so plot similarity was not checked.")
    if calibrated and not reviewed:
        explanations.append("The line for \"too similar\" was set using test stories an AI wrote, and no person "
                            "has checked them yet. Treat plot flags as a first pass.")
    if not calibrated:
        explanations.append("The line for \"too similar\" hasn't been tested on known copies yet. Treat plot "
                            "flags as rough.")
    return OriginalityReport(name_collisions=collisions, nearest_known_works=near, flagged=bool(collisions or over),
                             threshold=t, threshold_calibrated=calibrated, explanations=explanations)
