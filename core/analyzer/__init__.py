"""Archetype analyzer. STAND-IN for the Story Lens analyzer pipeline (see core/README.md).

Reads a story text, says which archetype each named character plays and how the hero reacts in each
archetypal encounter, with a verbatim evidence quote. Quotes that can't be found in the text are dropped,
so the analyzer can't invent evidence.
"""
from __future__ import annotations

from pydantic import BaseModel, Field, PrivateAttr

from core.llm import Provider, Usage
from core.locate import locate_quote
from core.taxonomy import ARCHETYPES, REACTIONS, ArchetypeId, ReactionId

PROMPT_VERSION = "analyzer-standin-2"  # 2: figure_name, word-for-word quotes


class DetectedCharacter(BaseModel):
    name: str
    archetype: ArchetypeId
    evidence: str = Field(description="A short verbatim quote from the text that shows this archetype")


class DetectedEncounter(BaseModel):
    beat_n: int = Field(description="Number of the beat where the encounter happens")
    figure_name: str = Field(description="The character the hero meets in this beat. Never the hero.")
    archetype: ArchetypeId
    reaction: ReactionId = Field(description="How the hero reacts, shown in what the hero does")
    evidence: str = Field(description="A short verbatim quote from that beat")


class Analysis(BaseModel):
    characters: list[DetectedCharacter]
    encounters: list[DetectedEncounter]
    _dropped: int = PrivateAttr(0)  # claims thrown away for lack of a real quote (not part of the model's schema)


def _vocab(items: list[dict]) -> str:
    return "\n".join(f"- {x['id']}: {x['summary']}" for x in items)


SYSTEM = f"""You read stories through a Jungian lens. You are careful and literal: you report only what the
text shows, and you quote it exactly.

Archetypes:
{_vocab(ARCHETYPES)}

Hero reactions (judge from what the hero does, not from what the narration claims):
{_vocab(REACTIONS)}"""


def analyze(text: str, *, hero_name: str, provider: Provider, model: str) -> tuple[Analysis, Usage]:
    prompt = f"""The protagonist is {hero_name}. Read the story outline below.

1. For every named character, give the one archetype they most clearly play, with a verbatim quote.
2. For every beat where {hero_name} meets an archetypal figure, give the beat number, figure_name (the OTHER
   character, never {hero_name}), that figure's archetype and {hero_name}'s reaction, with a quote from that
   beat. A beat can hold more than one encounter. Skip beats with no clear encounter.

Every evidence quote must be copied word for word from the outline. Do not paraphrase: a quote that is not
in the text is thrown away.

<outline>
{text}
</outline>"""
    analysis, usage = provider.complete(model=model, system=SYSTEM, prompt=prompt, schema=Analysis,
                                        context={"text": text, "hero_name": hero_name})
    claimed = len(analysis.characters) + len(analysis.encounters)
    analysis.characters = [c for c in analysis.characters if locate_quote(text, c.evidence)]
    analysis.encounters = [e for e in analysis.encounters if locate_quote(text, e.evidence)]
    analysis._dropped = claimed - len(analysis.characters) - len(analysis.encounters)
    return analysis, usage
