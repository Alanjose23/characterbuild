"""Motif and tale-type library. STAND-IN for the Story Lens / Motif Atlas library (see core/README.md).

Reads data/library.json (built by scripts/build_library.py from the Trilogy dataset, CC BY-SA 4.0;
see data/ATTRIBUTION.md). Loaded lazily on first use; a missing file gives an empty library.
Every entry is {kind, id, name, sources: [{title, culture, collector, data_source}]}; callers get copies.
"""
from __future__ import annotations

import copy
import json
from functools import lru_cache
from pathlib import Path

_PATH = Path(__file__).parent / "data" / "library.json"
KINDS = ("motif", "tale_type")
MAX_SOURCES = 10


@lru_cache(maxsize=4)
def _load(path: Path) -> dict[str, dict[str, dict]]:
    """kind -> id -> entry. Keyed by path so tests can point _PATH at a temp file."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {k: {} for k in KINDS}
    tale_types = {
        t["id"]: {"kind": "tale_type", "id": t["id"], "name": t["name"], "sources": t.get("sources", [])[:MAX_SOURCES]}
        for t in raw.get("tale_types", [])
    }
    motif_sources: dict[str, list[dict]] = {}
    for t in raw.get("tale_types", []):
        for mid in t.get("motifs", []):
            srcs = motif_sources.setdefault(mid, [])
            for s in t.get("sources", []):
                if len(srcs) < MAX_SOURCES and s not in srcs:
                    srcs.append(s)
    motifs = {
        m["id"]: {"kind": "motif", "id": m["id"], "name": m["name"], "sources": motif_sources.get(m["id"], [])}
        for m in raw.get("motifs", [])
    }
    return {"motif": motifs, "tale_type": tale_types}


def _lib() -> dict[str, dict[str, dict]]:
    return _load(_PATH)


def search(q: str = "", kind: str | None = None, limit: int = 25) -> list[dict]:
    """Case-insensitive substring match on id and name; empty q lists the first `limit` entries."""
    if kind is not None and kind not in KINDS:
        return []
    q = q.strip().lower()
    out = []
    for k in ([kind] if kind else ["tale_type", "motif"]):
        for e in _lib()[k].values():
            if len(out) >= limit:
                return out
            if not q or q in e["id"].lower() or q in e["name"].lower():
                out.append(copy.deepcopy(e))
    return out


def get(kind: str, id: str) -> dict | None:
    e = _lib().get(kind, {}).get(id)
    return copy.deepcopy(e) if e else None


def resolve(ref: str) -> dict | None:
    """'motif:B211.3' or 'tale_type:510A' -> entry, or None."""
    kind, sep, id_ = ref.partition(":")
    return get(kind.strip(), id_.strip()) if sep else None
