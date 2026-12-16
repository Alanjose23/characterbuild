"""Markdown export. The project-file (.json) export is just `forge.models.Project`, built in the browser."""
from __future__ import annotations

from core import library
from core.taxonomy import ARCHETYPES, PHASES, PLOT_FUNCTIONS, REACTIONS, label
from forge.models import FidelityReport, OriginalityReport, Outline

LIMITS = """> **About this outline.** It is a draft: you own it and you decide what to keep. Archetypes are a lens to
> think with, not a recipe, and this tool does not judge literary quality."""


def _emblem(a: str) -> str:
    return next((x["emblem"] for x in ARCHETYPES if x["id"] == a), "")


def to_markdown(outline: Outline, fidelity: FidelityReport | None = None,
                originality: OriginalityReport | None = None) -> str:
    names = {c.id: c.name for c in outline.cast}
    md = [f"# {outline.title}", "", f"*{outline.logline}*", ""]
    if outline.premise:
        md += [f"**Premise:** {outline.premise}", ""]
    md += ["## Cast", ""]
    for c in outline.cast:
        hero = " (hero)" if c.id == outline.arc.hero_id else ""
        md += [f"### {_emblem(c.archetype)} {c.name}{hero}",
               f"*{label(ARCHETYPES, c.archetype)} · {label(PLOT_FUNCTIONS, c.function)}*", "",
               f"- **Desire:** {c.desire}", f"- **Wound:** {c.wound}", f"- **Persona:** {c.persona}",
               f"- **Shadow trait:** {c.shadow_trait}", f"- **Contradiction:** {c.contradiction}"]
        md += [f"- **Relationship:** {r}" for r in c.relationships]
        md.append("")
    md += ["## Arc plan", "", f"Skeleton: {'Campbell (departure, initiation, return)' if outline.arc.skeleton == 'campbell' else 'free order'}", ""]
    for e in sorted(outline.arc.encounters, key=lambda e: e.order):
        phase = f" — {label(PHASES, e.phase)}" if e.phase else ""
        md.append(f"{e.order}. Meets {names.get(e.character_id, e.character_id)} "
                  f"({label(ARCHETYPES, e.archetype)}) → *{label(REACTIONS, e.intended_reaction).lower()}*{phase}")
    md += ["", "## Beats", ""]
    used_refs: list[str] = []
    for b in outline.beats:
        tags = []
        if b.encounter_order:
            tags.append(f"encounter {b.encounter_order}: {label(REACTIONS, b.intended_reaction).lower()}")
        tags += [f"source: {r}" for r in b.inspiration_refs]
        used_refs += [r for r in b.inspiration_refs if r not in used_refs]
        md.append(f"{b.n}. {b.summary}" + (f" `[{'; '.join(tags)}]`" if tags else ""))
    refs = used_refs + [f"{r.kind}:{r.id}" for r in outline.inspiration if f"{r.kind}:{r.id}" not in used_refs]
    if refs:
        md += ["", "## Inspiration sources", "",
               "Motifs are borrowed as inspiration only; no plot is copied. Motif and tale-type data: Trilogy "
               "dataset (https://github.com/j-hagedorn/trilogy), CC BY-SA 4.0.", ""]
        for r in refs:
            e = library.resolve(r)
            if not e:
                md.append(f"- `{r}` (not found in the library)")
                continue
            md.append(f"- **{e['name']}** (`{r}`)")
            md += [f"  - {s['title']} — {s['culture'] or 'culture unknown'}; collected in: {s['collector'] or 'unknown'}"
                   for s in e["sources"][:5]]
    if fidelity:
        md += ["", "## Fidelity check", "",
               f"Score {fidelity.fidelity_score:.0%} (archetypes {fidelity.archetype_fidelity:.0%}, "
               f"reactions {fidelity.reaction_fidelity:.0%}), analyzed by {fidelity.analyzer_model}.", ""]
        md += [f"- {n}" for n in fidelity.notes]
    if originality:
        md += ["", "## Originality check", "", "Flagged." if originality.flagged else "Nothing flagged.", ""]
        md += [f"- {x}" for x in originality.explanations]
    md += ["", "---", "", LIMITS, "",
           f"<sub>Generated with {outline.model}, prompt {outline.prompt_version}, cost ${outline.cost.usd:.4f}.</sub>", ""]
    return "\n".join(md)
