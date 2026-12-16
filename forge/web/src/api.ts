// Types mirror forge/models.py (the source of truth). Taxonomy ids are plain strings because the
// vocabulary is loaded from the server at runtime.

export type TaxItem = { id: string; label: string; summary: string; emblem?: string };
export type Taxonomy = {
  archetypes: TaxItem[];
  functions: TaxItem[];
  reactions: TaxItem[];
  phases: TaxItem[];
  skeletons: TaxItem[];
};
export type Health = {
  provider: 'fake' | 'anthropic';
  generator_model: string;
  analyzer_model: string;
  open_model?: string | null;
};

export type Source = { title: string; culture: string; collector: string; data_source: string };
export type InspirationKind = 'motif' | 'tale_type';
export type InspirationItem = { kind: InspirationKind; id: string; name: string; sources: Source[] };
export type InspirationRef = { kind: InspirationKind; id: string };

export type CastMember = {
  id: string;
  name: string;
  archetype: string;
  function: string;
  desire: string;
  wound: string;
  persona: string;
  shadow_trait: string;
  contradiction: string;
  relationships: string[];
};
export type Encounter = {
  order: number;
  archetype: string;
  character_id: string;
  intended_reaction: string;
  phase: string | null;
};
export type ArcPlan = { hero_id: string; encounters: Encounter[]; skeleton: string };
export type Spec = { premise: string; cast: CastMember[]; arc: ArcPlan; inspiration: InspirationRef[] };

export type Beat = {
  n: number;
  summary: string;
  character_ids: string[];
  encounter_order: number | null;
  intended_reaction: string | null;
  inspiration_refs: string[];
};
export type Cost = { usd: number; seconds: number; input_tokens: number; output_tokens: number };
export type Outline = {
  title: string;
  logline: string;
  premise: string;
  cast: CastMember[];
  arc: ArcPlan;
  beats: Beat[];
  inspiration: InspirationRef[];
  model: string;
  prompt_version: string;
  cost: Cost;
};

export type ArchetypeMiss = { character_id: string; intended: string; detected: string | null; beat_ns: number[] };
export type ReactionMiss = { encounter_order: number; intended: string; detected: string[]; beat_ns: number[] };
export type FidelityReport = {
  matched_archetypes: string[];
  missed_archetypes: ArchetypeMiss[];
  unexpected_archetypes: string[];
  matched_reactions: number[];
  missed_reactions: ReactionMiss[];
  archetype_fidelity: number;
  reaction_fidelity: number;
  fidelity_score: number;
  analyzer_model: string;
  notes: string[];
  cost: Cost;
};
export type ReviseRound = { round: number; fidelity_score: number; revised_beats: number[] };

export type NameCollision = { character_id: string; name: string; famous_as: string };
export type KnownWork = { title: string; similarity: number; source_url: string };
export type OriginalityReport = {
  name_collisions: NameCollision[];
  nearest_known_works: KnownWork[];
  flagged: boolean;
  threshold: number;
  threshold_calibrated: boolean;
  explanations: string[];
};

export class ApiError extends Error {}

const BASE = '/forge/api';

/**
 * FastAPI 422 details -> one plain sentence. ['body','spec','cast',0,'name'] reads "Character 1 name";
 * pydantic's "Value error, " prefix is dropped.
 */
const LOC_WORDS: Record<string, string> = { cast: 'Character', encounters: 'Encounter', beats: 'Beat' };

export function validationText(detail: { loc?: unknown[]; msg?: string }[]): string {
  const parts = detail.slice(0, 3).map((d) => {
    const where = (d.loc ?? []).filter((p) => !['body', 'spec', 'outline', 'arc'].includes(String(p)))
      .map((p) => (typeof p === 'number' ? String(p + 1) : LOC_WORDS[String(p)] ?? String(p).replace(/_/g, ' ')))
      .join(' ');
    const msg = String(d.msg ?? 'not valid').replace(/^Value error, /, '');
    return where ? `${where}: ${msg}` : msg.charAt(0).toUpperCase() + msg.slice(1);
  });
  return `The Forge could not accept this. ${parts.join('; ')}.`.replace(/\.\.$/, '.');
}

// Turns server errors into one short sentence a writer can act on.
async function errorText(res: Response): Promise<string> {
  const body = await res.json().catch(() => null);
  const detail = body?.detail;
  if (res.status === 422 && Array.isArray(detail)) return validationText(detail);
  if (typeof detail === 'string') return detail;
  return `The server answered with an error (${res.status}). Please try again.`;
}

async function call<T>(path: string, body?: unknown, asText = false): Promise<T> {
  let res: Response;
  try {
    res = await fetch(BASE + path, body === undefined ? undefined : {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  } catch {
    throw new ApiError("Can't reach the Forge server. Check that it is running, then try again.");
  }
  if (!res.ok) throw new ApiError(await errorText(res));
  return (asText ? res.text() : res.json()) as Promise<T>;
}

export const api = {
  health: () => call<Health>('/health'),
  taxonomy: () => call<Taxonomy>('/taxonomy'),
  inspiration: (q: string, kind?: InspirationKind | '') =>
    call<InspirationItem[]>(`/inspiration?${new URLSearchParams(kind ? { q, kind } : { q })}`),
  expand: (spec: Spec) => call<{ cast: CastMember[]; cost: Cost }>('/expand', { spec }),
  outline: (spec: Spec) => call<Outline>('/outline', { spec }),
  // analyzer_model must be health.analyzer_model or health.open_model; omitted means the default reader
  check: (outline: Outline, analyzerModel?: string) =>
    call<FidelityReport>('/check', { outline, analyzer_model: analyzerModel || undefined }),
  revise: (outline: Outline, report: FidelityReport) =>
    call<{ outline: Outline; report: FidelityReport; rounds: ReviseRound[] }>('/revise', { outline, report }),
  beat: (outline: Outline, n: number, note?: string) => call<Beat>('/beat', { outline, n, note: note || undefined }),
  originality: (outline: Outline) => call<OriginalityReport>('/originality', { outline }),
  exportMarkdown: (outline: Outline, fidelity: FidelityReport | null, originality: OriginalityReport | null) =>
    call<string>('/export/markdown', { outline, fidelity, originality }, true),
};
