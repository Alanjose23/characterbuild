"""Synthetic specs for evaluation runs: random casts and arcs with invented names, deterministic per seed."""
from __future__ import annotations

import random

from core.taxonomy import ARCHETYPES, PHASES, PLOT_FUNCTIONS, REACTIONS
from forge.models import _LABELS, ArcPlan, CastMember, Encounter, Spec
from forge.originality import famous_names

_ONSETS = "b d f g k l m n p r s t v z th sh br dr kr tr".split()
_VOWELS = "a e i o u a e i o u ai ou".split()  # repeats weight plain vowels
_CODAS = ["", "", "", "n", "r", "l", "s", "th"]
_ARCHS = [a["id"] for a in ARCHETYPES if a["id"] != "hero"]  # one hero per spec keeps the plan unambiguous
# Plot roles each archetype plausibly plays (the eval's own judgment, not a source). Random pairs like a Shadow
# who is a Helper made the generator pick one and ignore the other (judge report, D-021).
_FUNCS_FOR = {"shadow": ["villain", "false_hero"], "anima": ["sought_for_person", "helper", "donor"],
              "animus": ["sought_for_person", "helper", "dispatcher"], "wise_old_man": ["donor", "dispatcher", "helper"],
              "great_mother": ["donor", "helper", "villain"], "trickster": ["helper", "false_hero", "villain"],
              "child": ["sought_for_person", "helper"], "maiden": ["sought_for_person", "helper"],
              "self": ["donor", "dispatcher"]}
assert set(_FUNCS_FOR) == set(_ARCHS) and {f for v in _FUNCS_FOR.values() for f in v} <= {f["id"] for f in PLOT_FUNCTIONS}
# A hero's reactions tend to move from avoiding toward taking in; sorting by stage keeps arcs plausible.
_STAGE = {"projects": 0, "denies": 0, "flees": 0, "resists": 1, "identifies": 1, "confronts": 2, "accepts": 3,
          "integrates": 3}
assert set(_STAGE) == {r["id"] for r in REACTIONS}
FIXED_SEED = 1000


def _word(rng: random.Random) -> str:
    syllables = "".join(rng.choice(_ONSETS) + rng.choice(_VOWELS) for _ in range(rng.randint(2, 3)))
    return (syllables + rng.choice(_CODAS)).capitalize()


def _name(rng: random.Random, taken: set[str]) -> str:
    """A one- or two-word invented name; re-rolled on a famous name or a first name already in the cast."""
    while True:
        words = [_word(rng) for _ in range(rng.randint(1, 2))]
        first = words[0].casefold()
        if (not famous_names().keys() & {" ".join(words).casefold(), first} and first not in taken
                and not _LABELS.search(" ".join(words))):  # "Donor" and "Maiden" can come out of the syllables
            taken.add(first)
            return " ".join(words)


def random_spec(rng: random.Random) -> Spec:
    taken: set[str] = set()
    cast = [CastMember(id="c1", name=_name(rng, taken), archetype="hero", function="hero")]
    archs = [rng.choice(_ARCHS) for _ in range(rng.randint(2, 6))]
    cast += [CastMember(id=f"c{i}", name=_name(rng, taken), archetype=a, function=rng.choice(_FUNCS_FOR[a]))
             for i, a in enumerate(archs, start=2)]
    skeleton = rng.choice(["campbell", "free"])
    k = rng.randint(4, 8)
    phases = [PHASES[i]["id"] for i in sorted(rng.choices(range(len(PHASES)), k=k))] if skeleton == "campbell" \
        else [None] * k
    reactions = sorted((rng.choice(REACTIONS)["id"] for _ in phases), key=_STAGE.get)
    encounters = []
    for order, (phase, reaction) in enumerate(zip(phases, reactions), start=1):
        other = rng.choice(cast[1:])
        encounters.append(Encounter(order=order, archetype=other.archetype, character_id=other.id,
                                    intended_reaction=reaction, phase=phase))
    return Spec(cast=cast, arc=ArcPlan(hero_id="c1", encounters=encounters, skeleton=skeleton))


def random_specs(n: int, seed: int) -> list[Spec]:
    rng = random.Random(seed)
    return [random_spec(rng) for _ in range(n)]


def fixed_spec() -> Spec:
    """The single spec the diversity test draws every outline from."""
    return random_spec(random.Random(FIXED_SEED))
