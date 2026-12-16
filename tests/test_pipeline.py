import re
import pytest
from pydantic import ValidationError

from core.analyzer import Analysis, DetectedCharacter, DetectedEncounter, analyze
from core.llm import BudgetExceeded, BudgetGuard, FakeProvider, LLMError, Usage
from core.locate import locate_quote
from forge import pipeline
from forge.fakes import fake_draft, fake_provider
import json

from forge.models import ArcPlan, ArchetypeMiss, Encounter, Outline, ReactionMiss, Spec
from forge.pipeline import BeatOut, DraftOut, RevisedBeat, RevisionOut


def test_locate_quote_ignores_case_and_spacing():
    text = "Beat 3: Ira   blames\nOren for the fire."
    assert locate_quote(text, "ira blames oren") == (8, 25)
    assert locate_quote(text, "Ira forgives Oren") is None
    assert locate_quote(text, "   ") is None


def test_spec_validation(spec):
    data = spec.model_dump()
    data["arc"]["encounters"][0]["character_id"] = "h"
    with pytest.raises(ValidationError, match="can't meet themselves"):
        Spec.model_validate(data)
    data = spec.model_dump()
    data["arc"]["encounters"][0]["phase"] = None
    with pytest.raises(ValidationError, match="needs a phase"):
        Spec.model_validate(data)
    with pytest.raises(ValidationError):
        Spec(cast=spec.cast[:2], arc=spec.arc)  # fewer than 3 characters


def test_expand_keeps_writer_text(spec):
    cast, cost = pipeline.expand_cast(spec, fake_provider())
    oren = next(c for c in cast if c.id == "s")
    assert oren.desire == "To be seen first."  # the writer's text wins
    assert all(c.wound and c.persona and c.shadow_trait and c.contradiction for c in cast)
    assert cost.usd == 0


def test_draft_enforces_tags_from_plan(spec):
    outline = pipeline.generate(spec, fake_provider())
    assert 12 <= len(outline.beats) <= 20
    assert [b.n for b in outline.beats] == list(range(1, len(outline.beats) + 1))
    tagged = {b.encounter_order: b.intended_reaction for b in outline.beats if b.encounter_order}
    assert tagged == {e.order: e.intended_reaction for e in spec.arc.encounters}
    assert outline.prompt_version == pipeline.PROMPT_VERSION


def _beats(k, **kw):
    return [BeatOut(n=i, summary=f"beat {i}", character_ids=kw.get("ids", []),
                    inspiration_refs=kw.get("refs", [])) for i in range(1, k + 1)]


def test_draft_retries_once_then_rejects_wrong_beat_count(spec):
    short = FakeProvider({**fake_provider().fakers, DraftOut: lambda ctx: DraftOut(title="t", logline="l", beats=_beats(5))})
    with pytest.raises(LLMError, match="5 beats instead of 12"):
        pipeline.draft_outline(spec, short)
    assert len(short.calls) == 2  # the first answer plus one corrective retry


def test_draft_retry_can_fix_a_short_draft(spec):
    p = FakeProvider({**fake_provider().fakers, DraftOut: lambda ctx: DraftOut(title="t", logline="l",
                                                     beats=_beats(12 if ctx.get("retry") else 4))})
    assert len(pipeline.draft_outline(spec, p).beats) == 12
    assert [c for _, c in p.calls].count("DraftOut") == 2


def test_beat_plan_spreads_encounters_by_phase(spec):
    n, slots, phases = pipeline.beat_plan(spec)
    assert n == 12 and len(slots) == 4 and len(set(slots)) == 4
    assert [phases[b] for b in sorted(slots)] == ["departure", "initiation", "initiation", "return"]
    for k in range(4, 9):  # every allowed encounter count gets distinct slots inside 12-20 beats
        encs = [Encounter(order=i, archetype="shadow", character_id="s", intended_reaction="flees", phase="return")
                for i in range(1, k + 1)]
        n, slots, _ = pipeline.beat_plan(Spec(cast=spec.cast, arc=ArcPlan(hero_id="h", encounters=encs)))
        assert 12 <= n <= 20 and len(slots) == k and max(slots) <= n


def test_draft_drops_unknown_ids_and_refs(spec):
    p = FakeProvider({**fake_provider().fakers, DraftOut: lambda ctx: DraftOut(title="t", logline="l",
                                                     beats=_beats(12, ids=["h", "ghost"], refs=["motif:Z9"]))})
    b = pipeline.draft_outline(spec, p).beats[0]
    assert b.character_ids == ["h"] and b.encounter_order is None and b.inspiration_refs == []


def test_analysis_text_hides_labels(spec):
    text = pipeline.outline_text(pipeline.generate(spec, fake_provider()))
    # the fake writes archetype and reaction words into the prose on purpose; the labels and tags must not leak
    for word in ("Shadow trait", "Villain", "Donor", "encounter", "intended", "archetype"):
        assert word not in text


def _outline(spec):
    return pipeline.generate(spec, fake_provider())


def test_compare_counts_and_tolerance(spec):
    outline = _outline(spec)
    enc_beat = {b.encounter_order: b.n for b in outline.beats if b.encounter_order}
    analysis = Analysis(
        characters=[DetectedCharacter(name="ira vell", archetype="hero", evidence="x"),
                    DetectedCharacter(name="Oren Dask", archetype="shadow", evidence="x"),
                    DetectedCharacter(name="Mother Quill", archetype="great_mother", evidence="x"),
                    DetectedCharacter(name="Stranger", archetype="anima", evidence="x")],
        encounters=[
            DetectedEncounter(beat_n=enc_beat[1], figure_name="Mother Quill", archetype="great_mother",
                              reaction="resists", evidence="x"),
            DetectedEncounter(beat_n=enc_beat[2] + 1, figure_name="Oren Dask", archetype="shadow",
                              reaction="projects", evidence="x"),  # one beat late: still counts
            DetectedEncounter(beat_n=enc_beat[3] + 5, figure_name="Pim", archetype="trickster",
                              reaction="accepts", evidence="x"),  # far away: doesn't count
        ])
    r = pipeline.compare(outline, analysis, "test-model")
    assert r.matched_archetypes == ["h", "s"]
    assert {m.character_id: m.detected for m in r.missed_archetypes} == {"w": "great_mother", "t": None}
    assert r.unexpected_archetypes == ["anima", "great_mother"]
    assert r.matched_reactions == [1, 2]
    assert [m.encounter_order for m in r.missed_reactions] == [3, 4]
    assert r.missed_reactions[0].beat_ns == [enc_beat[3]]
    assert r.archetype_fidelity == 0.5 and r.reaction_fidelity == 0.5 and r.fidelity_score == 0.5
    assert any("Mother Quill" in n for n in r.notes)


def test_missing_encounter_beat_is_a_miss(spec):
    outline = _outline(spec)
    outline.beats = [b.model_copy(update={"encounter_order": None}) if b.encounter_order == 4 else b
                     for b in outline.beats]
    r = pipeline.compare(outline, Analysis(characters=[], encounters=[]), "m")
    miss = next(m for m in r.missed_reactions if m.encounter_order == 4)
    assert miss.beat_ns == [] and any("missing" in n for n in r.notes)


def test_analyzer_drops_unquotable_evidence():
    p = FakeProvider({Analysis: lambda ctx: Analysis(
        characters=[DetectedCharacter(name="A", archetype="hero", evidence="A walks"),
                    DetectedCharacter(name="B", archetype="shadow", evidence="invented quote")],
        encounters=[])})
    analysis, _ = analyze("Beat 1: A walks home.", hero_name="A", provider=p, model="m")
    assert [c.name for c in analysis.characters] == ["A"]


def test_full_loop_check_then_revise(spec):
    p = fake_provider()
    outline = _outline(spec)
    report = pipeline.check(outline, p)
    assert report.archetype_fidelity == 1.0
    assert [m.encounter_order for m in report.missed_reactions] == [4]  # the fake's planted miss
    planted = report.missed_reactions[0].beat_ns
    revised, after, rounds = pipeline.revise(outline, report, p)
    assert after.fidelity_score == 1.0 and len(rounds) == 1
    assert rounds[0]["revised_beats"] == planted
    changed = [b.n for b, o in zip(revised.beats, outline.beats) if b.summary != o.summary]
    assert changed == planted  # only the beats tied to misses were rewritten


def test_generator_and_analyzer_models_differ(spec):
    p = fake_provider()
    outline = pipeline.generate(spec, p)
    pipeline.check(outline, p)
    models = {schema: model for model, schema in p.calls}
    assert models["DraftOut"] != models["Analysis"]


def test_revise_stops_after_two_rounds(spec):
    p = fake_provider()
    outline = _outline(spec)
    report = pipeline.check(outline, p)
    stuck = FakeProvider({**p.fakers, Analysis: lambda ctx: Analysis(characters=[], encounters=[])})
    _, _, rounds = pipeline.revise(outline, report, stuck)
    assert len(rounds) == 2


def test_regenerate_single_beat(spec):
    p = fake_provider()
    outline = _outline(spec)
    n = next(b.n for b in outline.beats if b.encounter_order == 2)
    beat = pipeline.regenerate_beat(outline, n, p, note="more menace")
    assert beat.n == n and beat.encounter_order == 2 and "projects" in beat.summary
    with pytest.raises(ValueError):
        pipeline.regenerate_beat(outline, 99, p)


def test_budget_guard():
    g = BudgetGuard(daily_usd=0.01)
    g.check()
    g.charge(Usage(model="claude-opus-5-5", input_tokens=1000, output_tokens=1000))  # $0.024
    with pytest.raises(BudgetExceeded):
        g.check()


def test_usage_cost():
    assert Usage(model="claude-sonnet-5-5", input_tokens=1_000_000, output_tokens=100_000).usd == pytest.approx(3.0)
    assert Usage(model="fake:x", input_tokens=10**6).usd == 0


def test_free_skeleton_needs_no_phases(spec):
    encs = [Encounter(order=e.order, archetype=e.archetype, character_id=e.character_id,
                      intended_reaction=e.intended_reaction) for e in spec.arc.encounters]
    Spec(cast=spec.cast, arc=ArcPlan(hero_id="h", encounters=encs, skeleton="free"))


def test_compare_accepts_short_names(spec):
    outline = _outline(spec)
    analysis = Analysis(characters=[DetectedCharacter(name="Oren", archetype="shadow", evidence="x"),
                                    DetectedCharacter(name="Quill", archetype="wise_old_man", evidence="x"),
                                    DetectedCharacter(name="Vell", archetype="hero", evidence="x")],
                        encounters=[])
    assert pipeline.compare(outline, analysis, "m").matched_archetypes == ["h", "s", "w"]


def test_revise_cost_counts_rounds_that_were_not_kept(spec):
    p = fake_provider()
    outline = pipeline.generate(spec, p)
    report = pipeline.check(outline, p)
    stuck = FakeProvider({**p.fakers, Analysis: lambda ctx: Analysis(characters=[], encounters=[])})
    inner = stuck.complete

    def metered(**kw):  # every call "costs" 1000 input tokens so spend is visible
        out, _ = inner(**kw)
        return out, Usage(model=kw["model"], input_tokens=1000)
    stuck.complete = metered
    kept, kept_report, rounds = pipeline.revise(outline, report, stuck)
    assert len(rounds) == 2 and kept.beats == outline.beats  # nothing improved, so the original is kept...
    assert kept.cost.input_tokens == outline.cost.input_tokens + 2000  # ...but both rewrites are billed
    assert kept_report.cost.input_tokens == 2000  # and both re-checks


def test_names_must_be_unique_and_label_free(spec):
    for bad, msg in [("Oren Dask", "different name"), ("The Shadow", "label 'Shadow'"), ("hero", "label")]:
        data = spec.model_dump()
        data["cast"][3]["name"] = bad
        with pytest.raises(ValidationError, match=msg):
            Spec.model_validate(data)


def test_outline_is_cross_checked_like_spec(spec):
    data = json.loads(pipeline.generate(spec, fake_provider()).model_dump_json())
    data["arc"]["hero_id"] = "nobody"
    with pytest.raises(ValidationError, match="hero_id"):
        Outline.model_validate(data)


def test_reaction_must_be_toward_the_planned_character(spec):
    outline = _outline(spec)
    beat_of = {b.encounter_order: b.n for b in outline.beats if b.encounter_order}
    wrong_person = Analysis(characters=[], encounters=[
        DetectedEncounter(beat_n=beat_of[1], figure_name="Pim", archetype="trickster",
                          reaction="resists", evidence="x")])  # right beat and reaction, wrong character
    assert pipeline.compare(outline, wrong_person, "m").matched_reactions == []
    short_name = Analysis(characters=[], encounters=[
        DetectedEncounter(beat_n=beat_of[1], figure_name="Quill", archetype="wise_old_man",
                          reaction="resists", evidence="x")])
    assert pipeline.compare(outline, short_name, "m").matched_reactions == [1]


def test_every_planned_encounter_gets_a_beat_from_code(spec):
    p = FakeProvider({**fake_provider().fakers, DraftOut: lambda ctx: DraftOut(title="t", logline="l", beats=_beats(12))})
    tags = {b.encounter_order for b in pipeline.draft_outline(spec, p).beats} - {None}
    assert tags == {1, 2, 3, 4}


def test_draft_maps_names_to_ids(spec):
    p = FakeProvider({**fake_provider().fakers, DraftOut: lambda ctx: DraftOut(title="t", logline="l",
                                                     beats=_beats(12, ids=["Ira Vell", "s", "oren dask"]))})
    assert pipeline.draft_outline(spec, p).beats[0].character_ids == ["h", "s"]


def test_revise_ignores_report_entries_that_do_not_fit(spec):
    p = fake_provider()
    outline = _outline(spec)
    report = pipeline.check(outline, p)
    report.missed_reactions.append(ReactionMiss(encounter_order=99, intended="flees", detected=[], beat_ns=[50]))
    report.missed_archetypes.append(ArchetypeMiss(character_id="ghost", intended="self", detected=None, beat_ns=[1]))
    _, after, _ = pipeline.revise(outline, report, p)
    assert after.fidelity_score == 1.0


def test_locate_quote_tolerates_punctuation_not_paraphrase():
    text = "Beat 4: Ira’s hands shake, but she takes Pim's map."
    assert locate_quote(text, "Ira's hands shake but she takes") is not None  # curly vs straight, comma dropped
    assert locate_quote(text, "Ira's hands tremble") is None  # different words: not a quote
    assert locate_quote(text, "ra’s hands") is None  # must start on a word boundary



def test_label_leaks_are_found_case_sensitively(spec):
    o = _outline(spec)
    o.beats[0] = o.beats[0].model_copy(update={"summary": "Ira meets the Shadow, an archetypal foe, in a long shadow."})
    found = pipeline.label_leaks(o)
    assert "beat 1: 'Shadow'" in found and "beat 1: 'archetypal'" in found
    assert not any("shadow'" in f for f in found)  # lowercase prose is fine


def test_rewrite_refuses_beats_that_use_labels(spec):
    p = fake_provider()
    o = _outline(spec)
    leaky = FakeProvider({**p.fakers, RevisionOut: lambda ctx: RevisionOut(
        beats=[RevisedBeat(n=n, summary="Ira acts clearly as the Hero.") for n in ctx["targets"]])})
    with pytest.raises(LLMError, match="labels"):
        pipeline.regenerate_beat(o, 2, leaky)


def test_draft_repairs_encounter_beats_missing_their_figure(spec):
    p = FakeProvider({**fake_provider().fakers, DraftOut: lambda ctx: DraftOut(title="t", logline="l", beats=_beats(12))})
    o = pipeline.draft_outline(spec, p)
    assert [c for _, c in p.calls] == ["DraftOut", "RevisionOut"]  # one repair call for the 4 encounter beats
    slots = pipeline.beat_plan(spec)[1]
    assert all("when facing" in o.beats[n - 1].summary for n in slots)


def test_revision_targets_name_no_labels_and_stay_focused(spec):
    o = _outline(spec)
    report = pipeline.compare(o, Analysis(characters=[], encounters=[]), "m")  # everything missed
    targets = pipeline.revision_targets(o, report)
    assert len(targets) <= pipeline.MAX_TARGETS
    assert not any(pipeline.LEAK.search(t) for t in targets.values())
    enc_beats = {b.n for b in o.beats if b.encounter_order}
    assert set(targets) <= enc_beats | {1}  # encounter beats, plus a first appearance for the hero


def test_dropped_evidence_is_reported():
    from forge.pipeline import compare
    p = FakeProvider({Analysis: lambda ctx: Analysis(
        characters=[DetectedCharacter(name="A", archetype="hero", evidence="not in the text")], encounters=[])})
    analysis, _ = analyze("Beat 1: A walks home.", hero_name="A", provider=p, model="m")
    assert analysis._dropped == 1



def test_leak_check_leaves_ordinary_prose_alone(spec):
    o = _outline(spec)
    for text in ["Self-doubt grips Ira.", "Flees at dawn.", "Accepts nothing at first.", "A long shadow falls."]:
        o.beats[0] = o.beats[0].model_copy(update={"summary": text})
        assert not [x for x in pipeline.label_leaks(o) if x.startswith("beat 1:")], text  # fake sheets carry labels
    o = o.model_copy(update={"title": "The Trickster's Bargain"})
    assert "title: 'Trickster'" in pipeline.label_leaks(o)


def test_mentions_ignores_small_words_and_the_heros_surname():
    assert not pipeline._mentions("Ira walks of her own accord.", "Wren of the Marsh", "Ira Vell")
    assert not pipeline._mentions("Ira Vell walks.", "Tam Vell", "Ira Vell")
    assert pipeline._mentions("Tam waits.", "Tam Vell", "Ira Vell")


def test_archetype_misses_target_their_own_encounter_beat(spec):
    o = _outline(spec)
    o = o.model_copy(update={"beats": [b.model_copy(update={"character_ids": []}) for b in o.beats]})  # ids not found
    report = pipeline.compare(o, Analysis(characters=[], encounters=[]), "m")
    targets = pipeline.revision_targets(o, report)
    own: dict[str, int] = {}
    for b in o.beats:  # each character's first encounter beat
        for e in o.arc.encounters:
            if e.order == b.encounter_order:
                own.setdefault(e.character_id, b.n)
    for cid, n in own.items():
        assert "also let" in targets[n] or "without naming it" in targets[n], cid



def test_prompts_give_the_model_no_labels(spec):
    """Whatever the model is shown, it may copy; so the data in every prompt must be label-free (D-022)."""
    seen = []

    class Spy(FakeProvider):
        def complete(self, *, model, system, prompt, schema, context=None, max_tokens=None):
            if schema is not Analysis:  # the reader names archetypes by design; only the writer must not see them
                seen.append(prompt)
            return super().complete(model=model, system=system, prompt=prompt, schema=schema, context=context,
                                    max_tokens=max_tokens)

    p = Spy(fake_provider().fakers)
    o = pipeline.generate(spec, p)
    report = pipeline.check(o, p)
    pipeline.revise(o, report, p)
    pipeline.regenerate_beat(o, 2, p)
    for prompt in seen:
        body = re.split(r"Outline:|<outline>", prompt)[0]  # an outline is the model's own earlier output
        assert not pipeline.LEAK.search(body), (pipeline.LEAK.search(body), body[:300])



def test_reader_never_sees_label_words(spec):
    o = _outline(spec).model_copy(update={"title": "The Trickster's Bargain", "logline": "An archetypal tale."})
    o.beats[0] = o.beats[0].model_copy(update={"summary": "Ira meets the Shadow in a long shadow."})
    text = pipeline.outline_text(o)
    assert not pipeline.LEAK.search(text)
    assert "Title: The […]'s Bargain" in text and "a long shadow" in text  # prose stays
    assert "hidden from the reader" in " ".join(pipeline.compare(o, Analysis(characters=[], encounters=[]), "m").notes)


def test_echo_check_catches_pasted_plan_wording():
    pasted = "Peshith blames or idolizes Zailadroul for a trait that is really Peshith's own."
    assert pipeline.echoes(pasted)
    assert pipeline.echoes("Modros leaves the familiar world, faces the unknown, and comes back changed.")
    assert not pipeline.echoes("Peshith calls Zailadroul a coward, then flinches at his own reflection in the well.")


def test_rewrite_refuses_beats_that_echo_the_plan(spec):
    p = fake_provider()
    o = _outline(spec)
    echo = FakeProvider({**p.fakers, RevisionOut: lambda ctx: RevisionOut(beats=[RevisedBeat(
        n=n, summary="Ira takes the gift, advice or hard truth that Pim offers.") for n in ctx["targets"]])})
    with pytest.raises(LLMError, match="wording"):
        pipeline.regenerate_beat(o, 2, echo)



def test_draft_repairs_beats_that_echo_the_plan(spec):
    def draft(ctx):
        out = fake_draft(ctx)
        out.beats[0] = out.beats[0].model_copy(update={"summary": "Ira leaves the familiar world, faces the unknown."})
        return out
    p = FakeProvider({**fake_provider().fakers, DraftOut: draft})
    seen = {}
    rev = p.fakers[RevisionOut]
    p.fakers[RevisionOut] = lambda ctx: (seen.update(ctx["targets"]), rev(ctx))[1]
    pipeline.draft_outline(spec, p)
    assert "plan's wording" in seen.get(1, "")
