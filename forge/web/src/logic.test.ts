import { describe, expect, it } from 'vitest';
import type { CastMember, FidelityReport, Outline } from './api';
import { validationText } from './api';
import {
  buildSpec, emptyWorkspace, fidelityRows, labelInName, makeProject, parseProject, readerChoices, refLabel, validateSpec,
  type Workspace,
} from './logic';

const member = (id: string, archetype: string, name = id): CastMember => ({
  id, name, archetype, function: 'helper', desire: '', wound: '', persona: '', shadow_trait: '', contradiction: '',
  relationships: [],
});

function readyWorkspace(): Workspace {
  const cast = [member('h', 'hero', 'Ada'), member('s', 'shadow', 'Vex'), member('w', 'wise_old_man', 'Oren')];
  const enc = (key: string, character_id: string, archetype: string, phase: string) =>
    ({ key, character_id, archetype, intended_reaction: 'confronts', phase });
  return {
    ...emptyWorkspace(), cast, heroId: 'h',
    encounters: [enc('a', 's', 'shadow', 'departure'), enc('b', 'w', 'wise_old_man', 'initiation'),
      enc('c', 's', 'shadow', 'initiation'), enc('d', 'w', 'wise_old_man', 'return')],
  };
}

describe('buildSpec / validateSpec', () => {
  it('builds a valid spec with orders from list position', () => {
    const spec = buildSpec(readyWorkspace());
    expect(validateSpec(spec)).toEqual([]);
    expect(spec.arc.encounters.map((e) => e.order)).toEqual([1, 2, 3, 4]);
    expect(spec.arc.hero_id).toBe('h');
  });

  it('falls back to the Hero card when the chosen hero was removed', () => {
    expect(buildSpec({ ...readyWorkspace(), heroId: 'gone' }).arc.hero_id).toBe('h');
  });

  it('drops blank relationship lines', () => {
    const ws = readyWorkspace();
    ws.cast[0].relationships = ['Owes Vex', '', '  '];
    expect(buildSpec(ws).cast[0].relationships).toEqual(['Owes Vex']);
  });

  it('reports each rule the server enforces', () => {
    const ws = readyWorkspace();
    ws.cast = ws.cast.slice(0, 2);
    ws.encounters = ws.encounters.slice(0, 3).map((e, i) => (i === 0 ? { ...e, character_id: 'h', phase: null } : e));
    ws.encounters[1] = { ...ws.encounters[1], intended_reaction: '' };
    const errs = validateSpec(buildSpec(ws));
    expect(errs).toContain('Add at least 3 characters (you have 2).');
    expect(errs).toContain('Plan at least 4 encounters (you have 3).');
    expect(errs).toContain("Encounter 1: the hero can't meet themselves. Choose someone else.");
    expect(errs).toContain('Encounter 1: choose a phase (departure, initiation or return).');
    expect(errs).toContain('Encounter 2: choose how the hero reacts.');
    expect(errs).toContain('Encounter 2: choose who the hero meets.'); // its character was removed from the cast
  });

  it('does not need phases with the free skeleton, and sends none', () => {
    const ws = { ...readyWorkspace(), skeleton: 'free' };
    ws.encounters = ws.encounters.map((e) => ({ ...e, phase: null }));
    const spec = buildSpec(ws);
    expect(validateSpec(spec)).toEqual([]);
    expect(spec.arc.encounters.every((e) => e.phase === null)).toBe(true);
  });
});

describe('project files', () => {
  it('round-trips through makeProject and parseProject', () => {
    const ws = readyWorkspace();
    ws.inspiration = [{ kind: 'motif', id: 'B211.3', name: 'Speaking horse', sources: [] }];
    const parsed = parseProject(JSON.stringify(makeProject(ws)));
    if (!parsed.ok) throw new Error(parsed.error);
    expect(buildSpec(parsed.workspace)).toEqual(buildSpec(ws));
  });

  it('gives friendly errors for wrong files', () => {
    const err = (text: string) => { const r = parseProject(text); return r.ok ? null : r.error; };
    expect(err('not json')).toMatch(/isn't valid JSON/);
    expect(err('{"format":"other"}')).toMatch(/isn't an Archetype Forge project/);
    expect(err('{"format":"archetype-forge-project","version":2}')).toMatch(/version 2/);
    expect(err('{"format":"archetype-forge-project","version":1,"spec":{}}')).toMatch(/cast or arc/);
  });
});

describe('fidelityRows', () => {
  const ws = readyWorkspace();
  const spec = buildSpec(ws);
  const outline: Outline = {
    title: 'T', logline: 'L', premise: '', cast: spec.cast, arc: spec.arc, inspiration: [],
    beats: [{ n: 1, summary: 's', character_ids: ['h'], encounter_order: 1, intended_reaction: 'confronts', inspiration_refs: [] }],
    model: 'm', prompt_version: 'p', cost: { usd: 0, seconds: 0, input_tokens: 0, output_tokens: 0 },
  };
  const report: FidelityReport = {
    matched_archetypes: ['h', 'w'],
    missed_archetypes: [{ character_id: 's', intended: 'shadow', detected: 'trickster', beat_ns: [2, 5] }],
    unexpected_archetypes: ['trickster'],
    matched_reactions: [1, 2, 4],
    missed_reactions: [{ encounter_order: 3, intended: 'confronts', detected: ['flees'], beat_ns: [7] }],
    archetype_fidelity: 2 / 3, reaction_fidelity: 0.75, fidelity_score: 0.71, analyzer_model: 'a', notes: [],
    cost: { usd: 0, seconds: 0, input_tokens: 0, output_tokens: 0 },
  };

  it('links each miss to the beats that caused it', () => {
    const { characters, encounters } = fidelityRows(outline, report);
    expect(characters.find((r) => r.key === 's')).toMatchObject({ ok: false, intended: 'shadow', detected: ['trickster'], beats: [2, 5] });
    expect(characters.find((r) => r.key === 'h')).toMatchObject({ ok: true, detected: ['hero'], beats: [] });
    expect(encounters.find((r) => r.key === '3')).toMatchObject({ ok: false, detected: ['flees'], beats: [7], who: 'Encounter 3: meets Vex' });
    expect(encounters.filter((r) => r.ok).map((r) => r.key)).toEqual(['1', '2', '4']);
  });
});

describe('refLabel', () => {
  const known = [{ kind: 'motif' as const, id: 'B211.3', name: 'Speaking horse',
    sources: [{ title: 'The Goose Girl', culture: 'German', collector: 'Grimm', data_source: 'ATU' }] }];
  it('names known sources and falls back to the raw id', () => {
    expect(refLabel('motif:B211.3', known)).toBe('Motif B211.3: Speaking horse (German)');
    expect(refLabel('tale_type:510A', known)).toBe('tale_type:510A');
  });
});

describe('review fixes', () => {
  const tax = { archetypes: [{ id: 'shadow', label: 'Shadow', summary: '' }], functions: [{ id: 'donor', label: 'Donor', summary: '' }] };

  it('rejects empty, label and duplicate names', () => {
    for (const [name, msg] of [['', 'Give every character a name'], ['shadow', 'archetype or role'], [' Ada ', 'Two characters']]) {
      const ws = readyWorkspace();
      ws.cast[1].name = name;
      expect(validateSpec(buildSpec(ws), tax).join(' ')).toContain(msg);
    }
  });

  it('opens a damaged project without crashing and drops what it cannot use', () => {
    const proj = JSON.parse(JSON.stringify(makeProject(readyWorkspace())));
    proj.outline = { title: 'T', logline: 'L', cast: proj.spec.cast, arc: proj.spec.arc, model: 'm', prompt_version: 'p',
      beats: [{ n: 1, summary: 'x' }] }; // beat missing its arrays
    proj.fidelity = { fidelity_score: 1 }; // report missing its lists
    const r = parseProject(JSON.stringify(proj));
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    const beat = r.workspace.outline?.beats[0];
    if (beat) expect([beat.character_ids, beat.inspiration_refs]).toEqual([[], []]);
    expect(r.workspace.fidelity === null || Array.isArray(r.workspace.fidelity.missed_archetypes)).toBe(true);
  });
});

describe('UI review additions', () => {
  const labels = ['Shadow', 'Wise Old Man', 'Sought-for person', 'Self'];

  it('finds a label inside a name as a whole word, like the server', () => {
    expect(labelInName('Corvin the Shadow', labels)).toBe('Shadow');
    expect(labelInName('the wise old man of Fen', labels)).toBe('wise old man'); // the text as written, like the server
    expect(labelInName('Sought-for Person', labels)).toBe('Sought-for Person');
    expect(labelInName('Shadowmere', labels)).toBeNull();
    expect(labelInName('Selfridge', labels)).toBeNull();
    expect(labelInName('Élise Selfé', labels)).toBeNull(); // accented letters still count as part of the word
    expect(labelInName('Ada', [])).toBeNull();
  });

  it('blocks Generate for a name that contains a label, and for spacing-only duplicates', () => {
    const tax = { archetypes: [{ id: 'shadow', label: 'Shadow', summary: '' }], functions: [] };
    const ws = readyWorkspace();
    ws.cast[1].name = 'Vex the Shadow';
    expect(validateSpec(buildSpec(ws), tax).join(' ')).toContain('contains the word "Shadow"');
    ws.cast[1].name = 'Ada';
    ws.cast[0].name = '  ada ';
    expect(validateSpec(buildSpec(ws), tax).join(' ')).toContain('Two characters');
  });

  it('offers a reader choice only when the server has an open model', () => {
    expect(readerChoices(null)).toEqual([]);
    expect(readerChoices({ analyzer_model: 'claude-x', open_model: null })).toEqual([]);
    const c = readerChoices({ analyzer_model: 'claude-x', open_model: 'ollama:llama3.2:3b' });
    expect(c.map((x) => x.model)).toEqual(['claude-x', 'ollama:llama3.2:3b']);
    expect(c[1].label).toContain('Second opinion from a small open model');
  });

  it('turns a 422 into plain words', () => {
    expect(validationText([{ loc: ['body', 'spec'], msg: "Value error, the name 'The Shadow' contains the label 'Shadow'" }]))
      .toBe("The Forge could not accept this. The name 'The Shadow' contains the label 'Shadow'.");
    expect(validationText([{ loc: ['body', 'spec', 'cast', 0, 'name'], msg: 'String should have at most 80 characters' }]))
      .toBe('The Forge could not accept this. Character 1 name: String should have at most 80 characters.');
    expect(validationText([{ loc: ['body', 'spec', 'arc', 'encounters', 2, 'intended_reaction'], msg: 'Input should be valid.' }]))
      .toBe('The Forge could not accept this. Encounter 3 intended reaction: Input should be valid.');
  });
});
