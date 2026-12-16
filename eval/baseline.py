"""Plain-prompt baseline for the diversity and A/B evaluations: one generator call, no cast expansion, no checks."""
from __future__ import annotations

from core.llm import GENERATOR_MODEL, FakeProvider, LLMError, Meter, Provider
from core.taxonomy import ARCHETYPES, label
from forge.fakes import fake_draft, fake_provider
from forge.models import Beat, Cost, Outline, Spec
from forge.pipeline import MAX_BEATS, MIN_BEATS, DraftOut

PROMPT_VERSION = "baseline-1"
SYSTEM = "You are a helpful assistant."  # deliberately plain: none of the Forge drafting rules


class BaselineOut(DraftOut):
    """Same fields as the Forge draft; its own class so a FakeProvider can tell the two calls apart."""


def generate(spec: Spec, provider: Provider, model: str = GENERATOR_MODEL) -> Outline:
    cast = ", ".join(f"{c.name} ({label(ARCHETYPES, c.archetype)})" for c in spec.cast)
    prompt = f"Write a story outline of {MIN_BEATS} to {MAX_BEATS} beats with these characters and archetypes: {cast}."
    if spec.premise:
        prompt += f"\nPremise: {spec.premise}"
    out, usage = provider.complete(model=model, system=SYSTEM, prompt=prompt, schema=BaselineOut,
                                   context={"spec": spec})
    if not MIN_BEATS <= len(out.beats) <= MAX_BEATS:  # same rule the Forge drafter enforces
        raise LLMError(f"The baseline had {len(out.beats)} beats instead of {MIN_BEATS}-{MAX_BEATS}.")
    beats = [Beat(n=i, summary=b.summary) for i, b in enumerate(out.beats, start=1)]  # no tags: plain text only
    return Outline(title=out.title, logline=out.logline, premise=spec.premise, cast=spec.cast, arc=spec.arc,
                   beats=beats, model=model, prompt_version=PROMPT_VERSION, cost=Cost(**Meter([usage]).summary()))


def fake_baseline(ctx: dict) -> BaselineOut:
    return BaselineOut.model_validate(fake_draft(ctx).model_dump())


def fake_eval_provider() -> FakeProvider:
    """The Forge fakes plus the baseline fake. For smoke tests only, never for results."""
    return FakeProvider({**fake_provider().fakers, BaselineOut: fake_baseline})
