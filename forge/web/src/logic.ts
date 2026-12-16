import type {
  CastMember, FidelityReport, Health, InspirationItem, Outline, OriginalityReport, ReviseRound, Spec, TaxItem, Taxonomy,
} from './api';

export type DraftEncounter = {
  key: string; // stable id for drag-and-drop; order comes from list position
  character_id: string;
  archetype: string;
  intended_reaction: string;
  phase: string | null;
};

export type Workspace = {
  premise: string;
  cast: CastMember[];
  heroId: string;
  skeleton: string;
  encounters: DraftEncounter[];
  inspiration: InspirationItem[]; // full items so beat badges can show names and cultures
  outline: Outline | null;
  fidelity: FidelityReport | null;
  originality: OriginalityReport | null;
  revision: { start: number; rounds: ReviseRound[] } | null;
  stale: boolean; // the outline changed after a check, so its reports were dropped
};

export const LIMITS = { castMin: 3, castMax: 7, encMin: 4, encMax: 8, inspirationMax: 3, relationshipsMax: 10 };

export const emptyWorkspace = (): Workspace => ({
  premise: '', cast: [], heroId: '', skeleton: 'campbell', encounters: [], inspiration: [],
  outline: null, fidelity: null, originality: null, revision: null, stale: false,
});

export const newId = (prefix: string) => prefix + Math.random().toString(36).slice(2, 8);

export const labelOf = (items: TaxItem[], id: string | null | undefined) =>
  items.find((x) => x.id === id)?.label ?? id ?? '';

export const pct = (x: number) => `${Math.round(x * 100)}%`;

/** Readers the writer can pick for the fidelity check. Empty when the server has no open model (no choice to show). */
export function readerChoices(health: Pick<Health, 'analyzer_model' | 'open_model'> | null) {
  if (!health?.open_model) return [];
  return [
    { model: health.analyzer_model, label: `Claude reader (${health.analyzer_model}), the default` },
    { model: health.open_model, label: `Second opinion from a small open model (${health.open_model})` },
  ];
}

export function newCastMember(archetype: TaxItem): CastMember {
  return {
    id: newId('c'), name: '', archetype: archetype.id, // never default to the label: it would leak into the blind check
    function: archetype.id === 'hero' ? 'hero' : 'helper',
    desire: '', wound: '', persona: '', shadow_trait: '', contradiction: '', relationships: [],
  };
}

/** The chosen hero if still in the cast, else the first Hero card, else the first character. */
export function pickHero(cast: CastMember[], heroId: string): string {
  if (cast.some((c) => c.id === heroId)) return heroId;
  return (cast.find((c) => c.archetype === 'hero') ?? cast[0])?.id ?? '';
}

export function buildSpec(ws: Workspace): Spec {
  const campbell = ws.skeleton === 'campbell';
  return {
    premise: ws.premise,
    // the relationships textarea keeps blank lines while the writer types; drop them here
    cast: ws.cast.map((c) => ({ ...c, relationships: c.relationships.map((r) => r.trim()).filter(Boolean) })),
    arc: {
      hero_id: pickHero(ws.cast, ws.heroId),
      skeleton: ws.skeleton,
      encounters: ws.encounters.map((e, i) => ({
        order: i + 1, // list position, so orders are always 1..n and unique
        archetype: e.archetype,
        character_id: e.character_id,
        intended_reaction: e.intended_reaction,
        phase: campbell ? e.phase : null,
      })),
    },
    inspiration: ws.inspiration.map(({ kind, id }) => ({ kind, id })),
  };
}

// Same rule as the server (forge/models.py): collapse spaces, ignore case.
const key = (name: string) => name.split(/\s+/).filter(Boolean).join(' ').toLowerCase();
const escapeRe = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/** The archetype or role label a name contains as a whole word ("Corvin the Shadow" -> "Shadow"), like the server's check. */
export function labelInName(name: string, labels: string[]): string | null {
  if (!labels.length) return null;
  const re = new RegExp(`(?<![\\p{L}\\p{N}_])(${labels.map(escapeRe).join('|')})(?![\\p{L}\\p{N}_])`, 'iu');
  return re.exec(name)?.[1] ?? null;
}

/** Plain-language problems that would make the server reject the spec. Empty means ready. */
export function validateSpec(spec: Spec, tax?: Pick<Taxonomy, 'archetypes' | 'functions'>): string[] {
  const errs: string[] = [];
  const { cast, arc } = spec;
  const ids = new Set(cast.map((c) => c.id));
  // An archetype or role in a name would tell the analyzer the answer and spoil the blind check.
  const labels = [...(tax?.archetypes ?? []), ...(tax?.functions ?? [])].map((x) => x.label);
  const seen = new Set<string>();
  if (cast.length < LIMITS.castMin) errs.push(`Add at least ${LIMITS.castMin} characters (you have ${cast.length}).`);
  if (cast.length > LIMITS.castMax) errs.push(`Use at most ${LIMITS.castMax} characters (you have ${cast.length}).`);
  if (ids.size !== cast.length) errs.push('Two characters share the same id. Remove one and add it again.');
  for (const c of cast) {
    const k = key(c.name);
    const label = labelInName(c.name, labels);
    if (!k) errs.push('Give every character a name.');
    else if (label) errs.push(`"${c.name.trim()}" contains the word "${label}", which is an archetype or role. Give this character a name without it.`);
    else if (seen.has(k)) errs.push(`Two characters are named "${c.name.trim()}". Give each a different name.`);
    seen.add(k);
    if (c.relationships.length > LIMITS.relationshipsMax)
      errs.push(`${c.name || 'A character'}: keep relationships to ${LIMITS.relationshipsMax} lines or fewer.`);
  }
  if (!ids.has(arc.hero_id)) errs.push('Choose a hero from your cast.');
  const n = arc.encounters.length;
  if (n < LIMITS.encMin) errs.push(`Plan at least ${LIMITS.encMin} encounters (you have ${n}).`);
  if (n > LIMITS.encMax) errs.push(`Plan at most ${LIMITS.encMax} encounters (you have ${n}).`);
  for (const e of arc.encounters) {
    const at = `Encounter ${e.order}`;
    if (!ids.has(e.character_id)) errs.push(`${at}: choose who the hero meets.`);
    else if (e.character_id === arc.hero_id) errs.push(`${at}: the hero can't meet themselves. Choose someone else.`);
    if (!e.intended_reaction) errs.push(`${at}: choose how the hero reacts.`);
    if (arc.skeleton === 'campbell' && !e.phase) errs.push(`${at}: choose a phase (departure, initiation or return).`);
  }
  if (spec.inspiration.length > LIMITS.inspirationMax)
    errs.push(`Pick at most ${LIMITS.inspirationMax} inspiration sources.`);
  return [...new Set(errs)];
}

// ---- project file ----

export type ProjectFile = {
  format: 'archetype-forge-project';
  version: 1;
  spec: Spec;
  outline: Outline | null;
  fidelity: FidelityReport | null;
  originality: OriginalityReport | null;
};

export const makeProject = (ws: Workspace): ProjectFile => ({
  format: 'archetype-forge-project', version: 1, spec: buildSpec(ws),
  outline: ws.outline, fidelity: ws.fidelity, originality: ws.originality,
});

const isObj = (x: unknown): x is Record<string, any> => typeof x === 'object' && x !== null && !Array.isArray(x);
const arr = (x: unknown): any[] => (Array.isArray(x) ? x : []);
const objs = (x: unknown): Record<string, any>[] => arr(x).filter(isObj);
const num = (x: unknown) => (typeof x === 'number' && Number.isFinite(x) ? x : 0);
const str = (x: unknown, fallback = '') => (typeof x === 'string' ? x : fallback);

const cleanCast = (c: Record<string, any>): CastMember => ({
  id: String(c.id), name: str(c.name), archetype: str(c.archetype), function: str(c.function, 'helper'),
  desire: str(c.desire), wound: str(c.wound), persona: str(c.persona), shadow_trait: str(c.shadow_trait),
  contradiction: str(c.contradiction), relationships: arr(c.relationships).map(String),
});

function cleanOutline(o: unknown): Outline | null {
  if (!isObj(o) || !objs(o.beats).length || !Array.isArray(o.cast) || !isObj(o.arc)) return null;
  return {
    title: str(o.title), logline: str(o.logline), premise: str(o.premise), model: str(o.model), prompt_version: str(o.prompt_version),
    cast: objs(o.cast).map(cleanCast),
    arc: { hero_id: str(o.arc.hero_id), skeleton: str(o.arc.skeleton, 'campbell'), encounters: objs(o.arc.encounters) as Outline['arc']['encounters'] },
    beats: objs(o.beats).map((b, i) => ({
      n: num(b.n) || i + 1, summary: str(b.summary), character_ids: arr(b.character_ids).map(String),
      encounter_order: typeof b.encounter_order === 'number' ? b.encounter_order : null,
      intended_reaction: typeof b.intended_reaction === 'string' ? b.intended_reaction : null,
      inspiration_refs: arr(b.inspiration_refs).map(String),
    })),
    inspiration: objs(o.inspiration) as Outline['inspiration'],
    cost: { usd: num(o.cost?.usd), seconds: num(o.cost?.seconds), input_tokens: num(o.cost?.input_tokens), output_tokens: num(o.cost?.output_tokens) },
  };
}

const cleanFidelity = (f: Record<string, any>): FidelityReport => ({
  matched_archetypes: arr(f.matched_archetypes).map(String),
  missed_archetypes: objs(f.missed_archetypes).map((m) => ({
    character_id: String(m.character_id), intended: str(m.intended), detected: typeof m.detected === 'string' ? m.detected : null,
    beat_ns: arr(m.beat_ns).filter(Number.isInteger),
  })),
  unexpected_archetypes: arr(f.unexpected_archetypes).map(String),
  matched_reactions: arr(f.matched_reactions).filter(Number.isInteger),
  missed_reactions: objs(f.missed_reactions).map((m) => ({
    encounter_order: num(m.encounter_order), intended: str(m.intended), detected: arr(m.detected).map(String),
    beat_ns: arr(m.beat_ns).filter(Number.isInteger),
  })),
  archetype_fidelity: num(f.archetype_fidelity), reaction_fidelity: num(f.reaction_fidelity), fidelity_score: num(f.fidelity_score),
  analyzer_model: str(f.analyzer_model), notes: arr(f.notes).map(String),
  cost: { usd: num(f.cost?.usd), seconds: num(f.cost?.seconds), input_tokens: num(f.cost?.input_tokens), output_tokens: num(f.cost?.output_tokens) },
});

const cleanOriginality = (o: Record<string, any>): OriginalityReport => ({
  name_collisions: objs(o.name_collisions).map((c) => ({ character_id: String(c.character_id), name: str(c.name), famous_as: str(c.famous_as) })),
  nearest_known_works: objs(o.nearest_known_works).map((w) => ({ title: str(w.title), similarity: num(w.similarity), source_url: str(w.source_url) })),
  flagged: o.flagged === true, threshold: num(o.threshold), threshold_calibrated: o.threshold_calibrated === true,
  explanations: arr(o.explanations).map(String),
});

export type ParsedProject = { ok: true; workspace: Workspace; warnings: string[] } | { ok: false; error: string };

/**
 * Reads an opened project file. Every field the UI renders is coerced to the right shape, so a damaged or
 * hand-edited file can't crash the page; the server re-validates on every call anyway.
 */
export function parseProject(text: string): ParsedProject {
  let p: unknown;
  try {
    p = JSON.parse(text);
  } catch {
    return { ok: false, error: "This file isn't a project file (it isn't valid JSON)." };
  }
  if (!isObj(p) || p.format !== 'archetype-forge-project')
    return { ok: false, error: "This isn't an Archetype Forge project file." };
  if (p.version !== 1)
    return { ok: false, error: `This project file is version ${String(p.version)}. This Forge can only open version 1.` };
  const spec = p.spec;
  if (!isObj(spec) || !Array.isArray(spec.cast) || !isObj(spec.arc) || !Array.isArray(spec.arc.encounters)
      || !spec.cast.every((c: unknown) => isObj(c) && typeof c.id === 'string'))
    return { ok: false, error: 'This project file is damaged: its cast or arc plan is missing.' };

  const warnings: string[] = [];
  const outline = p.outline == null ? null : cleanOutline(p.outline);
  if (p.outline != null && !outline) warnings.push('The outline in this file was damaged, so it was left out.');
  // reports only make sense next to the outline they measured
  const fidelity = outline && isObj(p.fidelity) ? cleanFidelity(p.fidelity) : null;
  const originality = outline && isObj(p.originality) ? cleanOriginality(p.originality) : null;
  if ((p.fidelity != null && !fidelity) || (p.originality != null && !originality))
    warnings.push('A check result in this file could not be used. Run the check again.');

  return {
    ok: true,
    warnings,
    workspace: {
      premise: str(spec.premise),
      cast: spec.cast.map(cleanCast),
      heroId: str(spec.arc.hero_id),
      skeleton: spec.arc.skeleton === 'free' ? 'free' : 'campbell',
      encounters: objs(spec.arc.encounters).sort((a, b) => num(a.order) - num(b.order)).map((e) => ({
        key: newId('e'), character_id: str(e.character_id), archetype: str(e.archetype),
        intended_reaction: str(e.intended_reaction), phase: typeof e.phase === 'string' ? e.phase : null,
      })),
      // The file keeps only kind and id; App re-fetches names and sources after opening (raw ids show if that fails).
      inspiration: objs(spec.inspiration).filter((r) => r.kind === 'motif' || r.kind === 'tale_type')
        .map((r) => ({ kind: r.kind, id: String(r.id), name: String(r.id), sources: [] })),
      outline, fidelity, originality, revision: null, stale: false,
    },
  };
}

// ---- fidelity rows: intended vs detected, each mismatch tied to the beats behind it ----

export type FidelityRow = {
  key: string;
  who: string;
  intended: string;
  detected: string[];
  ok: boolean | null; // null: the report doesn't mention this one
  beats: number[];
};

export function fidelityRows(outline: Outline, report: FidelityReport) {
  const names = new Map(outline.cast.map((c) => [c.id, c.name]));
  const characters: FidelityRow[] = outline.cast.map((c) => {
    const miss = report.missed_archetypes.find((m) => m.character_id === c.id);
    const ok = report.matched_archetypes.includes(c.id) ? true : miss ? false : null;
    return {
      key: c.id, who: c.name, intended: miss?.intended ?? c.archetype,
      detected: ok ? [c.archetype] : miss?.detected ? [miss.detected] : [],
      ok, beats: miss?.beat_ns ?? [],
    };
  });
  const encounters: FidelityRow[] = [...outline.arc.encounters].sort((a, b) => a.order - b.order).map((e) => {
    const miss = report.missed_reactions.find((m) => m.encounter_order === e.order);
    const ok = report.matched_reactions.includes(e.order) ? true : miss ? false : null;
    return {
      key: String(e.order), who: `Encounter ${e.order}: meets ${names.get(e.character_id) ?? e.character_id}`,
      intended: miss?.intended ?? e.intended_reaction,
      detected: ok ? [e.intended_reaction] : miss?.detected ?? [],
      ok, beats: miss?.beat_ns ?? [],
    };
  });
  return { characters, encounters };
}

/** "motif:B211.3" -> "Motif B211.3: Speaking animal (German, Irish)", or the raw ref if we don't know it. */
export function refLabel(ref: string, known: InspirationItem[]): string {
  const item = known.find((i) => `${i.kind}:${i.id}` === ref);
  if (!item || item.name === item.id) return ref;
  const cultures = [...new Set(item.sources.map((s) => s.culture).filter(Boolean))].slice(0, 3);
  const kind = item.kind === 'motif' ? 'Motif' : 'Tale type';
  return `${kind} ${item.id}: ${item.name}${cultures.length ? ` (${cultures.join(', ')})` : ''}`;
}

/** True when the writer asked the system for less motion; drag animations and smooth scrolling are turned off. */
export const reducedMotion = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
