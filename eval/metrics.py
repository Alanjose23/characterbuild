"""Pure metric functions (no I/O), so they can be checked on hand-made inputs."""
from __future__ import annotations

import re
from collections import Counter
from itertools import combinations
from statistics import fmean, median

from forge.originality import cosine, vectorize


def distinct_n(texts: list[str], n: int) -> float:
    """Unique n-grams / total n-grams, pooled over all texts; n-grams never cross a text boundary."""
    grams = [tuple(w[i:i + n]) for t in texts for w in [re.findall(r"[a-z']+", t.lower())]
             for i in range(len(w) - n + 1)]
    return len(set(grams)) / len(grams) if grams else 0.0


def mean_pairwise_distance(texts: list[str]) -> float | None:
    """Mean of 1 - cosine over all pairs, using the TF-IDF stand-in `forge.originality.vectorize`."""
    vecs = [vectorize(t) for t in texts]
    d = [1 - cosine(a, b) for a, b in combinations(vecs, 2)]
    return fmean(d) if d else None


def cohen_kappa(a: list[str], b: list[str]) -> float | None:
    """None when chance agreement is 1 (both raters used one and the same label): kappa is undefined then."""
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in ca) / (n * n)
    return None if pe == 1 else (po - pe) / (1 - pe)


def stats(xs: list[float]) -> dict:
    return {"mean": round(fmean(xs), 4), "median": round(median(xs), 4)} if xs else {"mean": None, "median": None}
