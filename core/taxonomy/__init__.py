"""Shared vocabulary. STAND-IN for the Story Lens `core/taxonomy` (see core/README.md)."""
from pathlib import Path
from typing import Literal

import yaml

_DIR = Path(__file__).parent


def _load(name: str) -> list[dict]:
    return yaml.safe_load((_DIR / f"{name}.yaml").read_text(encoding="utf-8"))


ARCHETYPES = _load("archetypes")
PLOT_FUNCTIONS = _load("plot_functions")
REACTIONS = _load("reactions")
PHASES = _load("phases")
SKELETONS = [
    {"id": "campbell", "label": "Campbell's three phases", "summary": "Departure, initiation, return."},
    {"id": "free", "label": "Free order", "summary": "Encounters in the order you set, no fixed phases."},
]

# Literal types built from the YAML, so pydantic validates input and structured outputs get enums.
ArchetypeId = Literal[tuple(a["id"] for a in ARCHETYPES)]  # type: ignore[valid-type]
FunctionId = Literal[tuple(f["id"] for f in PLOT_FUNCTIONS)]  # type: ignore[valid-type]
ReactionId = Literal[tuple(r["id"] for r in REACTIONS)]  # type: ignore[valid-type]
PhaseId = Literal[tuple(p["id"] for p in PHASES)]  # type: ignore[valid-type]
SkeletonId = Literal[tuple(s["id"] for s in SKELETONS)]  # type: ignore[valid-type]


def label(kind: list[dict], id_: str) -> str:
    return next((x["label"] for x in kind if x["id"] == id_), id_)


def as_dict() -> dict:
    return {
        "archetypes": ARCHETYPES,
        "functions": PLOT_FUNCTIONS,
        "reactions": REACTIONS,
        "phases": PHASES,
        "skeletons": SKELETONS,
    }
