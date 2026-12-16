import json, sys
sys.path.insert(0, ".")
from forge.models import Outline
from forge.pipeline import compare, beat_plan, label_leaks
from core.analyzer import Analysis, DetectedCharacter, DetectedEncounter
src, labels = sys.argv[1], json.load(open(sys.argv[2]))
for i, l in enumerate(open(src)):
    r = json.loads(l); o = Outline.model_validate(r["final_outline"]); L = labels[str(i)]
    a = Analysis(characters=[DetectedCharacter(name=n, archetype=x, evidence="-") for n, x in L["characters"].items()],
                 encounters=[DetectedEncounter(beat_n=b, figure_name=f, archetype="hero", reaction=x, evidence="-")
                             for b, f, x in L["encounters"] if x != "none"])
    rep = compare(o, a, "agent")
    names = {c.id: c.name for c in o.cast}
    print(f"== spec {i}: AGENT archetype {len(rep.matched_archetypes)}/{len(o.cast)}  reaction {len(rep.matched_reactions)}/{len(o.arc.encounters)}  skeleton={o.arc.skeleton}")
    for c in o.cast: print(f"   {c.name}: intended {c.archetype}/{c.function}  agent {L['characters'].get(c.name)}")
    for e in sorted(o.arc.encounters, key=lambda e: e.order):
        where = [b.n for b in o.beats if b.encounter_order == e.order]
        print(f"   enc {e.order} [{e.phase}] beat {where} {names[e.character_id]} -> {e.intended_reaction}  {'HIT' if e.order in rep.matched_reactions else 'miss'}")
    print("   author-run before:", r["before"].get("archetype_fidelity"), r["before"].get("reaction_fidelity"), " after:", r["after"].get("archetype_fidelity"), r["after"].get("reaction_fidelity"), " rounds:", r["rounds"])
    print("   leaks:", label_leaks(o))
