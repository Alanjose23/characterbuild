"""Generation and checking pipeline (build prompt section 5, steps 1-5).

The model writes; code is the source of truth for ids, beat numbers and the planned encounter tags.
"""
from __future__ import annotations

import json
import re

from pydantic import BaseModel, ValidationError

from core import library
from core.analyzer import Analysis, analyze
from core.llm import ANALYZER_MODEL, GENERATOR_MODEL, LLMError, Meter, Provider
from core.taxonomy import ARCHETYPES, PHASES, PLOT_FUNCTIONS, REACTIONS, label
from forge.models import (ArchetypeMiss, Beat, CastMember, Cost, FidelityReport, Outline, ReactionMiss, Spec)

PROMPT_VERSION = "forge-6"  # forge-6: draft repair also fixes echoes; forge-5: no pasted plan wording (D-023); forge-4: no labels in the cast JSON (D-022); forge-2: code-made beat plan (D-019); forge-3: no labels in instructions (D-021)
MIN_BEATS, MAX_BEATS = 12, 20
MAX_REVISION_ROUNDS = 2
MAX_TARGETS = 8  # beats one revision round may rewrite
SHEET_FIELDS = ("desire", "wound", "persona", "shadow_trait", "contradiction")

SYSTEM = """You are the drafting partner in a writing workshop called Archetype Forge. You write story
OUTLINES and character sheets, never finished prose. Use plain language a 10th grader can read.

Rules you always follow:
- Every character is specific: a concrete desire, a particular wound, and a real contradiction between
  the public mask (persona) and the hidden shadow trait. An archetype label alone is not a character.
- Show reactions in action: what a character does, says or chooses, not narration that names the feeling.
- All characters and names are original. Never use real people, copyrighted characters, or names of famous
  characters. Never imitate the style of a named living author.
- Never write Jungian or plot-role labels into sheets or beats: no archetype names (Hero, Shadow, Anima, Animus,
  Trickster, Wise Old Man, Great Mother, Divine Child, Maiden, Self), no role names (Villain, Donor, Helper,
  Dispatcher, False hero) and no word "archetype". Show them through what characters do.
- Folktale motifs are inspiration only: borrow the motif, never a plot. Never stereotype a culture."""


# ---- what the model returns (kept separate from the domain models so the model can't set ids/tags) ----

class SheetOut(BaseModel):
    id: str
    name: str
    desire: str
    wound: str
    persona: str
    shadow_trait: str
    contradiction: str


class CastOut(BaseModel):
    characters: list[SheetOut]


class BeatOut(BaseModel):
    n: int  # helps the model keep count; code numbers beats by position
    summary: str
    character_ids: list[str]
    inspiration_refs: list[str]


class DraftOut(BaseModel):
    title: str
    logline: str
    beats: list[BeatOut]


class RevisedBeat(BaseModel):
    n: int
    summary: str


class RevisionOut(BaseModel):
    beats: list[RevisedBeat]


# How each planned reaction looks on the page. No labels, so instructions can't leak into the text (D-021).
IN_ACTION = {
    "projects": "{hero} blames or idolizes {figure} for a trait that is really {hero}'s own",
    "identifies": "{hero} copies {figure} so completely that {hero} loses their own voice and choices",
    "denies": "{hero} refuses to admit that what {figure} shows them matters, and acts as if nothing happened",
    "resists": "{hero} pushes back against what {figure} asks or offers",
    "flees": "{hero} leaves, hides from or runs away from {figure}",
    "confronts": "{hero} faces {figure} directly and pays a price for it",
    "accepts": "{hero} takes the gift, advice or hard truth that {figure} offers",
    "integrates": "{hero} takes {figure}'s quality into themselves and acts differently because of it",
}
assert set(IN_ACTION) == {r["id"] for r in REACTIONS}

# Case-sensitive on purpose: "the Shadow" is a label, "a long shadow" is prose, and "Self-doubt" is prose too.
# Reaction labels are plain verbs ("Flees at dawn."), so they aren't leaks. Same labels models._LABELS bans in names.
# A few words have almost no use outside the theory, so they count in any case.
LEAK = re.compile(r"(?i:\b(?:archetyp\w*|tricksters?|anima|divine child|sought-for person)\b)|\b(?:" + "|".join(
    re.escape(x["label"]) for x in sorted(ARCHETYPES + PLOT_FUNCTIONS, key=lambda x: -len(x["label"])))
    + r")\b(?!-)")


def _grams(text: str, n: int = 5) -> set[tuple[str, ...]]:
    w = re.findall(r"[\w']+", text.casefold())
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


# Five words in a row from the plan's own wording or the taxonomy's definitions: the writer pasted the instruction
# instead of writing the scene, and the reader (who knows the same definitions) may just match the words (D-023).
# shortcut: catches copies of 5+ words only; short templates ("pushes back against what") slip through.
_ECHO = set().union(*(_grams(seg) for t in IN_ACTION.values() for seg in re.split(r"\{\w+\}", t)),
                    *(_grams(x["summary"]) for x in ARCHETYPES + PLOT_FUNCTIONS + REACTIONS))


def echoes(text: str) -> bool:
    return bool(_grams(text) & _ECHO)


def label_leaks(outline) -> list[str]:
    found = [f"{f}: '{m.group(0)}'" for f in ("title", "logline") for m in LEAK.finditer(getattr(outline, f))]
    found += [f"beat {b.n}: '{m.group(0)}'" for b in outline.beats for m in LEAK.finditer(b.summary)]
    return found + [f"{c.name}'s sheet: '{m.group(0)}'" for c in outline.cast for f in SHEET_FIELDS
                    for m in LEAK.finditer(getattr(c, f))]


def _action(reaction: str, hero: str, figure: str) -> str:
    return IN_ACTION[reaction].format(hero=hero, figure=figure)


def _mentions(text: str, name: str, hero: str) -> bool:
    """True if the text names this character: any capitalized part of their name that the hero's name doesn't share."""
    parts = [w for w in name.split() if w[:1].isupper() and w not in hero.split()] or [name]
    return any(re.search(rf"\b{re.escape(w)}\b", text) for w in parts)


# ---- helpers ----

def _add(a: Cost, b: Cost) -> Cost:
    return Cost(**{k: getattr(a, k) + getattr(b, k) for k in Cost.model_fields})


def _cost(meter: Meter, base: Cost | None = None) -> Cost:
    c = Cost(**meter.summary())
    return _add(c, base) if base else c


def _hero(cast: list[CastMember], hero_id: str) -> CastMember:
    return next(c for c in cast if c.id == hero_id)


def _summary(items: list[dict], id_: str) -> str:
    return next(x["summary"] for x in items if x["id"] == id_)


def _cast_json(cast: list[CastMember], hero_id: str) -> str:
    # what each one is like and does, never the label: models copy labels from their input into the story (D-022)
    hero = next(c.name for c in cast if c.id == hero_id)
    named = lambda t: re.sub(r"\bthe hero\b", hero, t, flags=re.I)  # "the hero" got copied into sheets (D-023)
    return json.dumps([{
        "id": c.id, "name": c.name, "what_they_are": named(_summary(ARCHETYPES, c.archetype)),
        "role_in_plot": named(_summary(PLOT_FUNCTIONS, c.function)), **{f: getattr(c, f) for f in SHEET_FIELDS},
        "relationships": c.relationships,
    } for c in cast], indent=1, ensure_ascii=False)


def _arc_text(spec_or_outline) -> str:
    cast = {c.id: c for c in spec_or_outline.cast}
    hero = cast[spec_or_outline.arc.hero_id].name
    lines = []
    for e in sorted(spec_or_outline.arc.encounters, key=lambda e: e.order):
        phase = f" [{label(PHASES, e.phase)}]" if e.phase else ""
        lines.append(f"{e.order}.{phase} {_action(e.intended_reaction, hero, cast[e.character_id].name)}")
    return "\n".join(lines)


def _inspiration_text(refs) -> tuple[str, set[str]]:
    lines, allowed = [], set()
    for ref in refs:
        key = f"{ref.kind}:{ref.id}"
        entry = library.resolve(key)
        if not entry:
            continue
        allowed.add(key)
        cultures = sorted({s["culture"] for s in entry["sources"] if s.get("culture")})[:5]
        lines.append(f"- {key}: {entry['name']} (found in tales from: {', '.join(cultures) or 'unknown'})")
    return "\n".join(lines), allowed


def outline_text(outline: Outline) -> str:
    """The outline as the analyzer sees it: no archetype, function or reaction labels, so the check is blind.

    Label words the writer model put in the prose are hidden too (D-026): titles and sheets leaked them in run 7.
    """
    parts = [f"Title: {outline.title}", f"Logline: {outline.logline}", "", "Characters:"]
    for c in outline.cast:
        parts += [f"### {c.name}", f"Wants: {c.desire}", f"Wound: {c.wound}", f"Public face: {c.persona}",
                  f"Hidden side: {c.shadow_trait}", f"Inner conflict: {c.contradiction}", ""]
    parts.append("Beats:")
    parts += [f"Beat {b.n}: {b.summary}" for b in outline.beats]
    return LEAK.sub("[…]", "\n".join(parts))


# ---- step 1: expand the cast ----

def expand_cast(spec: Spec, provider: Provider, model: str = GENERATOR_MODEL) -> tuple[list[CastMember], Cost]:
    meter = Meter()
    prompt = f"""Turn these character cards into full character sheets for one original story.
{f'Writer premise: {spec.premise}' if spec.premise else ''}
Protagonist id: {spec.arc.hero_id}

Cards (JSON):
{_cast_json(spec.cast, spec.arc.hero_id)}

For each card return id (unchanged), name, desire, wound, persona, shadow_trait, contradiction.
If the writer already filled a field, return it exactly as written. Fill every empty field. Keep each field
to one or two sentences. Make the contradiction a real tension between persona and shadow trait.
what_they_are and role_in_plot describe the kind of figure; write this particular person (a concrete want, a
specific hurt from their past), and don't repeat those descriptions."""
    out, usage = provider.complete(model=model, system=SYSTEM, prompt=prompt, schema=CastOut,
                                   context={"spec": spec})
    meter.add(usage)
    by_id = {s.id: s for s in out.characters}
    cast = []
    for c in spec.cast:
        s = by_id.get(c.id)
        if not s:
            raise LLMError(f"The model skipped the character card '{c.name}'. Try again.")
        filled = {f: getattr(c, f) or getattr(s, f) for f in SHEET_FIELDS}  # writer's text always wins
        try:  # validated, not model_copy'd: an over-long field must fail here, as a model error, not later
            cast.append(CastMember.model_validate({**c.model_dump(), "name": c.name or s.name, **filled}))
        except ValidationError:
            raise LLMError(f"The model's sheet for '{c.name}' was too long or malformed. Try again.") from None
    return cast, _cost(meter)


# ---- step 2: draft the outline ----

def beat_plan(spec: Spec) -> tuple[int, dict, dict]:
    """Code decides how many beats there are and which beat delivers each encounter; the model writes them.

    Returns (beat count, {beat n: Encounter}, {beat n: phase id}); phases only with Campbell's skeleton.
    Small models given only "12 to 20 beats" wrote one beat per encounter (open-model run, 2026-12-15).
    """
    campbell = spec.arc.skeleton == "campbell"
    rank = {p["id"]: i for i, p in enumerate(PHASES)}
    encs = sorted(spec.arc.encounters, key=lambda e: (rank[e.phase] if campbell else 0, e.order))
    n = min(MAX_BEATS, max(MIN_BEATS, 2 * len(encs) + 4))
    gap = (n - 1) / (len(encs) + 1)  # >= 2 for 4-8 encounters, so slots never collide
    slots = {round(1 + (i + 1) * gap): e for i, e in enumerate(encs)}
    phases, current = {}, PHASES[0]["id"]
    for b in range(1, n + 1):
        if b in slots:
            current = slots[b].phase or current
        if campbell:
            phases[b] = current
    return n, slots, phases


def _plan_text(spec: Spec, n: int, slots: dict, phases: dict) -> str:
    names = {c.id: c.name for c in spec.cast}
    hero = names[spec.arc.hero_id]
    lines = []
    for b in range(1, n + 1):
        tag = f" [{label(PHASES, phases[b])}]" if b in phases else ""
        if e := slots.get(b):
            lines.append(f"Beat {b}{tag}: ENCOUNTER {e.order}. {hero} meets {names[e.character_id]}: "
                         f"{_action(e.intended_reaction, hero, names[e.character_id])}. {hero} is the one who acts. "
                         "Show it through one concrete act, line of dialogue or choice, in your own words.")
        else:
            lines.append(f"Beat {b}{tag}: your choice; move the story toward what comes next.")
    return "\n".join(lines)


def _build(spec, out, to_id, slots, allowed_refs, model, meter, base_cost):
    beats = [Beat(
        n=i,
        summary=b.summary,
        character_ids=list(dict.fromkeys(to_id[k] for x in b.character_ids if (k := to_id.get(x) or _key(x)) in to_id)),
        encounter_order=slots[i].order if i in slots else None,
        intended_reaction=slots[i].intended_reaction if i in slots else None,
        inspiration_refs=[r for r in b.inspiration_refs if r in allowed_refs],
    ) for i, b in enumerate(out.beats, start=1)]
    outline = Outline(title=out.title, logline=out.logline, premise=spec.premise, cast=spec.cast, arc=spec.arc,
                      beats=beats, inspiration=spec.inspiration, model=model, prompt_version=PROMPT_VERSION,
                      cost=_cost(meter, base_cost))
    return beats, outline


def _fits(summary: str) -> bool:
    try:
        Beat(n=1, summary=summary)
        return True
    except ValidationError:
        return False


def draft_outline(spec: Spec, provider: Provider, model: str = GENERATOR_MODEL, base_cost: Cost | None = None) -> Outline:
    meter = Meter()
    insp, allowed_refs = _inspiration_text(spec.inspiration)
    n, slots, phases = beat_plan(spec)
    prompt = f"""Write a beat outline for an original story: exactly {n} beats, one for each line of the plan below.
{f'Writer premise: {spec.premise}' if spec.premise else ''}
Protagonist: {_hero(spec.cast, spec.arc.hero_id).name} (id {spec.arc.hero_id})

Cast (JSON):
{_cast_json(spec.cast, spec.arc.hero_id)}

Beat plan:
{_plan_text(spec, n, slots, phases)}

For each beat give n (its number), a summary of 1 to 3 sentences, and character_ids: the ids of the characters
present. In encounter beats, show the planned reaction in action, not only in narration.
{f'''Optional folktale inspiration (borrow the motif only, never a plot):
{insp}
When a beat uses one of these, put its key (e.g. "{next(iter(allowed_refs))}") in inspiration_refs.'''
 if allowed_refs else 'No inspiration sources were chosen: inspiration_refs must be empty.'}

Also give a title and a one-sentence logline."""
    ctx = {"spec": spec, "n": n, "slots": slots}
    out, usage = provider.complete(model=model, system=SYSTEM, prompt=prompt, schema=DraftOut, context=ctx)
    meter.add(usage)
    ok = lambda o: MIN_BEATS <= len(o.beats) <= MAX_BEATS and len(o.beats) >= max(slots)
    if not ok(out):  # one corrective retry: small models often stop early
        retry = f"{prompt}\n\nYour last answer had {len(out.beats)} beats. Write all {n}, one per line of the plan."
        out, usage = provider.complete(model=model, system=SYSTEM, prompt=retry, schema=DraftOut,
                                       context={**ctx, "retry": True})
        meter.add(usage)
        if not ok(out):
            raise LLMError(f"The draft had {len(out.beats)} beats instead of {n}. Try again.")
    # models sometimes return names instead of ids; accept both
    to_id = {c.id: c.id for c in spec.cast} | {_key(c.name): c.id for c in spec.cast}
    try:  # ValidationError text quotes the model's output: never let it reach a traceback or a log
        beats, outline = _build(spec, out, to_id, slots, allowed_refs, model, meter, base_cost)
    except ValidationError:
        raise LLMError("The model's draft was too long or malformed. Try again.") from None
    # One repair pass, in code's terms: an encounter beat must show its figure, and no beat may carry labels.
    names = {c.id: c.name for c in spec.cast}
    hero = names[spec.arc.hero_id]
    fix = {n: f"this beat must show {hero} meeting {names[e.character_id]}: "
              f"{_action(e.intended_reaction, hero, names[e.character_id])}"
           for n, e in slots.items() if not _mentions(beats[n - 1].summary, names[e.character_id], hero)}
    for b in beats:
        if m := LEAK.search(b.summary):
            fix[b.n] = (fix.get(b.n, "keep what happens") + f"; do not use the label word '{m.group(0)}', "
                        "show it through action instead")
        elif echoes(b.summary):
            fix[b.n] = (fix.get(b.n, "keep what happens") + "; this copies the plan's wording: write it as a "
                        "scene in your own words, with one concrete act, line of dialogue or choice")
    if fix:
        try:
            outline, _, cost = _rewrite(outline, fix, provider, model)
            outline.cost = _add(outline.cost, cost)
        except LLMError:  # the draft itself is fine and paid for; the check will show what the repair missed
            pass
    return outline


def generate(spec: Spec, provider: Provider, model: str = GENERATOR_MODEL) -> Outline:
    cast, cost = expand_cast(spec, provider, model)
    return draft_outline(spec.model_copy(update={"cast": cast}), provider, model, base_cost=cost)


# ---- steps 3-4: analyze and compare ----

def _key(name: str) -> str:
    return " ".join(name.split()).casefold()


def same_person(full: str, detected: str) -> bool:
    """The analyzer may shorten "Ira Vell" to "Ira" or "Vell"."""
    return _key(detected) == _key(full) or _key(detected) in _key(full).split()


def detected_archetype(name: str, analysis: Analysis):
    """Exact name match first; else a unique detected short name (cast names are unique, see models)."""
    exact = [d.archetype for d in analysis.characters if _key(d.name) == _key(name)]
    if exact:
        return exact[0]
    short = [d.archetype for d in analysis.characters if same_person(name, d.name)]
    return short[0] if len(short) == 1 else None


def compare(outline: Outline, analysis: Analysis, analyzer_model: str, tolerance: int = 1) -> FidelityReport:
    """Intended vs detected. A reaction counts if detected within `tolerance` beats of a beat meant to deliver it."""
    intended_archs = {c.archetype for c in outline.cast}
    matched_a, missed_a = [], []
    for c in outline.cast:
        got = detected_archetype(c.name, analysis)
        if got == c.archetype:
            matched_a.append(c.id)
        else:
            missed_a.append(ArchetypeMiss(character_id=c.id, intended=c.archetype, detected=got,
                                          beat_ns=[b.n for b in outline.beats if c.id in b.character_ids]))
    unexpected = sorted({d.archetype for d in analysis.characters} - intended_archs)

    matched_r, missed_r = [], []
    names = {c.id: c.name for c in outline.cast}
    for e in sorted(outline.arc.encounters, key=lambda e: e.order):
        where = [b.n for b in outline.beats if b.encounter_order == e.order]
        near = [d.reaction for d in analysis.encounters  # right place AND toward the right character
                if same_person(names[e.character_id], d.figure_name)
                and any(abs(d.beat_n - n) <= tolerance for n in where)]
        if e.intended_reaction in near:
            matched_r.append(e.order)
        else:
            missed_r.append(ReactionMiss(encounter_order=e.order, intended=e.intended_reaction,
                                         detected=sorted(set(near)), beat_ns=where))

    a_fid = len(matched_a) / len(outline.cast)
    r_fid = len(matched_r) / len(outline.arc.encounters)
    notes = [f"{names[m.character_id]} was meant to read as {label(ARCHETYPES, m.intended)} but the reader saw "
             f"{label(ARCHETYPES, m.detected) if m.detected else 'no clear archetype'}." for m in missed_a]
    for m in missed_r:
        where = f"beats {', '.join(map(str, m.beat_ns))}" if m.beat_ns else "no beat (the encounter is missing)"
        seen = ", ".join(label(REACTIONS, r) for r in m.detected) or "no clear reaction"
        notes.append(f"Encounter {m.encounter_order} should show the hero {label(REACTIONS, m.intended).lower()} "
                     f"in {where}; the reader saw {seen.lower()}.")
    notes += [f"The reader also saw a {label(ARCHETYPES, a)} that you didn't plan." for a in unexpected]
    return FidelityReport(matched_archetypes=matched_a, missed_archetypes=missed_a, unexpected_archetypes=unexpected,
                          matched_reactions=matched_r, missed_reactions=missed_r, archetype_fidelity=a_fid,
                          reaction_fidelity=r_fid, fidelity_score=(a_fid + r_fid) / 2,
                          analyzer_model=analyzer_model,
                          notes=notes + _leak_note(leaks := label_leaks(outline)) + _echo_note(outline),
                          label_leaks=leaks, dropped_evidence=getattr(analysis, "_dropped", 0))  # stand-in extra; the real core may lack it


def _echo_note(outline: Outline) -> list[str]:
    ns = [str(b.n) for b in outline.beats if echoes(b.summary)]
    return [f"Beat{'s' if len(ns) > 1 else ''} {', '.join(ns)} copy the plan's wording instead of telling the "
            "story, so the reader may be matching words. Rewrite them in your own words."] if ns else []


def _leak_note(leaks: list[str]) -> list[str]:
    return [f"Labels appear in the text ({', '.join(leaks[:4])}{'…' if len(leaks) > 4 else ''}). "
            "They were hidden from the reader so the check stayed blind; consider rewording them."] if leaks else []


def check(outline: Outline, provider: Provider, model: str = ANALYZER_MODEL) -> FidelityReport:
    meter = Meter()
    hero = _hero(outline.cast, outline.arc.hero_id)
    analysis, usage = analyze(outline_text(outline), hero_name=hero.name, provider=provider, model=model)
    meter.add(usage)
    report = compare(outline, analysis, model)
    report.cost = _cost(meter)
    return report


# ---- step 5: revise misses, and regenerate a single beat ----

def _rewrite(outline: Outline, targets: dict[int, str], provider: Provider, model: str) -> tuple[Outline, set[int], Cost]:
    """Rewrite only the beats in `targets` (beat n -> what to fix). Other beats are untouched."""
    meter = Meter()
    listing = "\n".join(f"Beat {b.n}{' (REWRITE)' if b.n in targets else ''}: {b.summary}" for b in outline.beats)
    asks = "\n".join(f"- Beat {n}: {why}" for n, why in sorted(targets.items()))
    prompt = f"""Here is a beat outline. Rewrite ONLY the beats marked REWRITE, so they fix the problems listed.
Keep each rewritten beat 1 to 3 sentences, consistent with the beats around it, and keep the same characters.

Cast (JSON):
{_cast_json(outline.cast, outline.arc.hero_id)}

Planned encounters:
{_arc_text(outline)}

Outline:
{listing}

Fix:
{asks}

Return only the rewritten beats, with their numbers."""
    out, usage = provider.complete(model=model, system=SYSTEM, prompt=prompt, schema=RevisionOut,
                                   context={"outline": outline, "targets": targets})
    meter.add(usage)
    # a rewrite that writes labels into the text is refused: the beat keeps its old version
    new = {b.n: b.summary for b in out.beats if b.n in targets and not LEAK.search(b.summary)
           and not echoes(b.summary) and _fits(b.summary)}
    beats = [b.model_copy(update={"summary": new[b.n]}) if b.n in new else b for b in outline.beats]
    return outline.model_copy(update={"beats": beats}), set(new), _cost(meter)


def revision_targets(outline: Outline, report: FidelityReport) -> dict[int, str]:
    names = {c.id: c.name for c in outline.cast}
    hero = names[outline.arc.hero_id]
    encounters = {e.order: e for e in outline.arc.encounters}
    beats = {b.n for b in outline.beats}
    targets: dict[int, str] = {}
    for m in report.missed_reactions:  # the report comes from the client: skip anything that doesn't fit
        e = encounters.get(m.encounter_order)
        if not e:
            continue
        for n in (n for n in m.beat_ns if n in beats):
            targets[n] = (f"make this happen on the page, with {hero} as the one who acts: "
                          f"{_action(e.intended_reaction, hero, names[e.character_id])}. Show it through one "
                          "concrete act, line of dialogue or choice, in your own words; don't copy this sentence")
    for m in report.missed_archetypes:
        if m.character_id not in names or len(targets) >= MAX_TARGETS:
            continue
        a = next(x for x in ARCHETYPES if x["id"] == m.intended)
        # their own encounter beats carry the most weight; touching every appearance rewrites the whole outline
        # (by the code-made encounter tag, not character_ids, which miss short forms of a name)
        own = [b.n for b in outline.beats if b.encounter_order and encounters.get(b.encounter_order)
               and encounters[b.encounter_order].character_id == m.character_id]
        for n in (own or [n for n in m.beat_ns if n in beats])[:1]:
            ask = f"let {names[m.character_id]}'s actions show this, without naming it: {a['summary']}"
            targets[n] = f"{targets[n]}; also {ask}" if n in targets else ask
    return targets


def revise(outline: Outline, report: FidelityReport, provider: Provider, gen_model: str = GENERATOR_MODEL,
           analyzer_model: str = ANALYZER_MODEL, max_rounds: int = MAX_REVISION_ROUNDS):
    """Up to `max_rounds` of rewrite-misses-then-recheck. Returns the best (outline, report) and the round log.

    The returned costs cover every round, including rounds whose version wasn't kept.
    """
    best = (outline, report)
    gen_cost, check_cost = outline.cost, Cost()
    rounds = []
    for i in range(1, max_rounds + 1):
        targets = revision_targets(outline, report)
        if not targets:
            break
        outline, _, cost = _rewrite(outline, targets, provider, gen_model)
        gen_cost = _add(gen_cost, cost)
        report = check(outline, provider, analyzer_model)
        check_cost = _add(check_cost, report.cost)
        rounds.append({"round": i, "fidelity_score": report.fidelity_score, "revised_beats": sorted(targets)})
        if report.fidelity_score > best[1].fidelity_score:
            best = (outline, report)
        if report.fidelity_score == 1.0:
            break
    if not rounds:
        return best[0], best[1], rounds
    return (best[0].model_copy(update={"cost": gen_cost}), best[1].model_copy(update={"cost": check_cost}), rounds)


def regenerate_beat(outline: Outline, n: int, provider: Provider, note: str = "",
                    model: str = GENERATOR_MODEL) -> Beat:
    beat = next((b for b in outline.beats if b.n == n), None)
    if beat is None:
        raise ValueError(f"There is no beat {n}.")
    why = "write a fresh version of this beat that still delivers the same encounter and reaction"
    revised, done, _ = _rewrite(outline, {n: f"{why}. Writer's note: {note}" if note else why}, provider, model)
    if n not in done:
        raise LLMError(f"The model's new beat {n} was missing, used archetype labels or copied the plan's "
                       "wording. Try again.")
    return next(b for b in revised.beats if b.n == n)
