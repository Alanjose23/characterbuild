import pytest

from forge.models import ArcPlan, CastMember, Encounter, Spec


@pytest.fixture
def spec() -> Spec:
    cast = [
        CastMember(id="h", name="Ira Vell", archetype="hero", function="hero"),
        CastMember(id="s", name="Oren Dask", archetype="shadow", function="villain", desire="To be seen first."),
        CastMember(id="w", name="Mother Quill", archetype="wise_old_man", function="donor"),
        CastMember(id="t", name="Pim", archetype="trickster", function="helper"),
    ]
    encounters = [
        Encounter(order=1, archetype="wise_old_man", character_id="w", intended_reaction="resists", phase="departure"),
        Encounter(order=2, archetype="shadow", character_id="s", intended_reaction="projects", phase="initiation"),
        Encounter(order=3, archetype="trickster", character_id="t", intended_reaction="accepts", phase="initiation"),
        Encounter(order=4, archetype="shadow", character_id="s", intended_reaction="integrates", phase="return"),
    ]
    return Spec(premise="A lighthouse keeper's apprentice.", cast=cast,
                arc=ArcPlan(hero_id="h", encounters=encounters, skeleton="campbell"))
