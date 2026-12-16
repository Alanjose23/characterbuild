"""Forge data models (build prompt section 4). These are also the HTTP API contract."""
from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from core.taxonomy import ARCHETYPES, PLOT_FUNCTIONS, ArchetypeId, FunctionId, PhaseId, ReactionId, SkeletonId

Text = Field(default="", max_length=2000)  # caps every free-text field a writer can send
Short = Annotated[str, Field(max_length=300)]
Id = Annotated[str, Field(max_length=60)]
# A name containing a label would tell the blind analyzer the answer.
_LABELS = re.compile(r"\b(" + "|".join(re.escape(x["label"]) for x in ARCHETYPES + PLOT_FUNCTIONS) + r")\b", re.I)


def check_cast_and_arc(cast: list["CastMember"], arc: "ArcPlan") -> None:
    """Cross-field rules shared by Spec and Outline (both arrive from the browser)."""
    ids = {c.id for c in cast}
    if len(ids) != len(cast):
        raise ValueError("cast member ids must be unique")
    names = [" ".join(c.name.split()).casefold() for c in cast]
    if len(set(names)) != len(names):
        raise ValueError("each character needs a different name")
    for c in cast:
        if m := _LABELS.search(c.name):
            raise ValueError(f"the name '{c.name}' contains the label '{m.group(1)}'; give the character a real name")
    if arc.hero_id not in ids:
        raise ValueError("arc.hero_id must be a cast member")
    for e in arc.encounters:
        if e.character_id not in ids:
            raise ValueError(f"encounter {e.order} names an unknown character")
        if e.character_id == arc.hero_id:
            raise ValueError(f"encounter {e.order}: the hero can't meet themselves")
    orders = [e.order for e in arc.encounters]
    if len(set(orders)) != len(orders):
        raise ValueError("encounter orders must be unique")
    if arc.skeleton == "campbell" and any(e.phase is None for e in arc.encounters):
        raise ValueError("with Campbell's skeleton, every encounter needs a phase")


class CastMember(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=80)
    archetype: ArchetypeId
    function: FunctionId
    desire: str = Text
    wound: str = Text
    persona: str = Text
    shadow_trait: str = Text
    contradiction: str = Text  # how persona and shadow pull against each other (section 3)
    relationships: list[Short] = Field(default_factory=list, max_length=10)


class Encounter(BaseModel):
    order: int = Field(ge=1)
    archetype: ArchetypeId
    character_id: str
    intended_reaction: ReactionId
    phase: PhaseId | None = None


class ArcPlan(BaseModel):
    hero_id: str
    encounters: list[Encounter] = Field(min_length=4, max_length=8)
    skeleton: SkeletonId = "campbell"


class InspirationRef(BaseModel):
    kind: Literal["motif", "tale_type"]
    id: str = Field(max_length=40)


class Spec(BaseModel):
    """What the writer sets up on the cast board and arc planner."""

    premise: str = Text  # optional one-line idea from the writer
    cast: list[CastMember] = Field(min_length=3, max_length=7)
    arc: ArcPlan
    inspiration: list[InspirationRef] = Field(default_factory=list, max_length=3)

    @model_validator(mode="after")
    def _refs(self):
        check_cast_and_arc(self.cast, self.arc)
        return self


class Beat(BaseModel):
    n: int = Field(ge=1)
    summary: str = Field(max_length=3000)
    character_ids: list[Id] = Field(default_factory=list, max_length=7)
    encounter_order: int | None = None
    intended_reaction: ReactionId | None = None
    inspiration_refs: list[Id] = Field(default_factory=list, max_length=3)  # "motif:B211.3" or "tale_type:510A"


class Cost(BaseModel):
    usd: float = 0.0
    seconds: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0


class Outline(BaseModel):
    title: str = Field(max_length=200)
    logline: str = Field(max_length=1000)
    premise: str = Text
    cast: list[CastMember] = Field(min_length=3, max_length=7)
    arc: ArcPlan
    beats: list[Beat] = Field(min_length=1, max_length=20)
    inspiration: list[InspirationRef] = Field(default_factory=list, max_length=3)
    model: str
    prompt_version: str
    cost: Cost = Field(default_factory=Cost)

    @model_validator(mode="after")
    def _refs(self):
        check_cast_and_arc(self.cast, self.arc)
        return self


class ArchetypeMiss(BaseModel):
    character_id: str
    intended: ArchetypeId
    detected: ArchetypeId | None
    beat_ns: list[int]  # beats this character appears in: where to look and what to revise


class ReactionMiss(BaseModel):
    encounter_order: int
    intended: ReactionId
    detected: list[ReactionId]  # what the analyzer saw near the right place instead
    beat_ns: list[int]  # beats that are meant to deliver this encounter


class FidelityReport(BaseModel):
    matched_archetypes: list[str]  # character ids
    missed_archetypes: list[ArchetypeMiss]
    unexpected_archetypes: list[ArchetypeId]
    matched_reactions: list[int]  # encounter orders
    missed_reactions: list[ReactionMiss]
    archetype_fidelity: float
    reaction_fidelity: float
    fidelity_score: float
    analyzer_model: str
    notes: list[str]
    label_leaks: list[str] = Field(default_factory=list)  # Jungian labels found in the text: the check gets too easy
    dropped_evidence: int = 0  # analyzer claims thrown away because their quote wasn't in the text
    cost: Cost = Field(default_factory=Cost)


class NameCollision(BaseModel):
    character_id: str
    name: str
    famous_as: str  # the famous character it matches


class KnownWork(BaseModel):
    title: str
    similarity: float
    source_url: str = ""


class OriginalityReport(BaseModel):
    name_collisions: list[NameCollision]
    nearest_known_works: list[KnownWork]
    flagged: bool
    threshold: float
    threshold_calibrated: bool  # False until scripts/calibrate_originality.py has been run on real near-copies
    explanations: list[str]


class Project(BaseModel):
    """The project file a writer exports and opens again. The server never stores it."""

    format: Literal["archetype-forge-project"] = "archetype-forge-project"
    version: Literal[1] = 1
    spec: Spec
    outline: Outline | None = None
    fidelity: FidelityReport | None = None
    originality: OriginalityReport | None = None
