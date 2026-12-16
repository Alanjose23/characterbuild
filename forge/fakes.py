"""Deterministic fakes for offline dev and tests (FORGE_FAKE=1). NOT model output; never use for results.

The fake drafter deliberately leaves the last encounter's reaction out of the first draft, and the fake
analyzer only "detects" what is literally written, so the offline app exercises the check -> revise loop.
"""
from __future__ import annotations

import re

from core.analyzer import Analysis, DetectedCharacter, DetectedEncounter
from core.llm import FakeProvider
from core.taxonomy import ARCHETYPES, REACTIONS
from forge.pipeline import BeatOut, CastOut, DraftOut, MIN_BEATS, RevisedBeat, RevisionOut, SheetOut

_IDS = [a["id"] for a in ARCHETYPES]


def _mark(archetype: str) -> str:  # a code, not the label: the reader's text hides label words (D-026)
    return f"carries mark no. {_IDS.index(archetype) + 1}"


def fake_cast(ctx: dict) -> CastOut:
    return CastOut(characters=[SheetOut(
        id=c.id, name=c.name,
        desire=c.desire or f"{c.name} wants to keep a promise made long ago.",
        wound=c.wound or f"{c.name} once failed someone who trusted them.",
        persona=c.persona or f"In public {c.name} {_mark(c.archetype)}.",
        shadow_trait=c.shadow_trait or "A buried envy they never admit.",
        contradiction=c.contradiction or "The mask of calm hides the envy that drives every choice.",
    ) for c in ctx["spec"].cast])


def fake_draft(ctx: dict) -> DraftOut:
    spec = ctx["spec"]
    names = {c.id: c.name for c in spec.cast}
    hero = names[spec.arc.hero_id]
    n, slots = ctx.get("n", MIN_BEATS), ctx.get("slots", {})
    last = max(slots) if slots else None
    refs = [f"{r.kind}:{r.id}" for r in spec.inspiration]
    beats = []
    for b in range(1, n + 1):
        if e := slots.get(b):
            other = names[e.character_id]
            summary = (f"{hero} hesitates near {other} and says nothing." if b == last  # planted miss
                       else f"{hero} {e.intended_reaction} when facing {other}.")
            ids = [spec.arc.hero_id, e.character_id]
        else:
            summary = (f"{hero} lives an ordinary life and feels something is missing." if b == 1
                       else f"{hero} travels on and thinks about what happened.")
            ids = [spec.arc.hero_id]
        beats.append(BeatOut(n=b, summary=summary, character_ids=ids, inspiration_refs=refs[:1] if b == 1 else []))
    return DraftOut(title=f"The Road of {hero}", logline=f"{hero} must face what they fear to become whole.",
                    beats=beats)


def fake_revision(ctx: dict) -> RevisionOut:
    outline, targets = ctx["outline"], ctx["targets"]
    names = {c.id: c.name for c in outline.cast}
    hero = names[outline.arc.hero_id]
    out = []
    for b in outline.beats:
        if b.n not in targets:
            continue
        others = [names[c] for c in b.character_ids if c != outline.arc.hero_id] or ["the world"]
        verb = b.intended_reaction or "confronts"
        out.append(RevisedBeat(n=b.n, summary=f"{hero} {verb} when facing {others[0]}, and acts on it."))
    return RevisionOut(beats=out)


def fake_analysis(ctx: dict) -> Analysis:
    text, hero = ctx["text"], ctx["hero_name"]
    chars = []
    for name, body in re.findall(r"^### (.+)\n((?:.+\n?)*)", text, flags=re.M):
        if m := re.search(r"carries mark no\. (\d+)", body):
            chars.append(DetectedCharacter(name=name, archetype=_IDS[int(m.group(1)) - 1], evidence=m.group(0)))
    arch_of = {c.name: c.archetype for c in chars}
    encs = []
    for n, summary in re.findall(r"^Beat (\d+): (.+)$", text, flags=re.M):
        for r in REACTIONS:
            m = re.search(rf"\b{r['id']}\b when facing ([\w ]+?)[,.]", summary)
            if m and m.group(1) in arch_of:
                encs.append(DetectedEncounter(beat_n=int(n), figure_name=m.group(1),
                                              archetype=arch_of[m.group(1)], reaction=r["id"],
                                              evidence=f"{hero} {m.group(0)}"))
    return Analysis(characters=chars, encounters=encs)


def fake_provider() -> FakeProvider:
    return FakeProvider({CastOut: fake_cast, DraftOut: fake_draft, RevisionOut: fake_revision,
                         Analysis: fake_analysis})
