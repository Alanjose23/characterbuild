import { useState } from 'react';
import type { Beat, InspirationItem, Outline, Taxonomy } from '../api';
import { labelOf, refLabel } from '../logic';

type Props = {
  outline: Outline;
  tax: Taxonomy;
  inspiration: InspirationItem[];
  flashBeat: number | null;
  busy: string | null;
  onChange: (outline: Outline) => void;
  onRegenerate: (n: number, note: string) => void;
};

export function OutlineEditor({ outline, tax, inspiration, flashBeat, busy, onChange, onRegenerate }: Props) {
  const [notes, setNotes] = useState<Record<number, string>>({});
  const names = new Map(outline.cast.map((c) => [c.id, c.name]));
  const meets = new Map(outline.arc.encounters.map((e) => [e.order, names.get(e.character_id) ?? e.character_id]));
  const setBeat = (n: number, patch: Partial<Beat>) =>
    onChange({ ...outline, beats: outline.beats.map((b) => (b.n === n ? { ...b, ...patch } : b)) });

  return (
    <>
      <div className="outline-head">
        <label htmlFor="ol-title">Title</label>
        <input id="ol-title" className="title-input" value={outline.title} maxLength={200}
          onChange={(e) => onChange({ ...outline, title: e.target.value })} />
        <label htmlFor="ol-logline">Logline (the whole story in one or two sentences)</label>
        <textarea id="ol-logline" rows={2} value={outline.logline} maxLength={1000}
          onChange={(e) => onChange({ ...outline, logline: e.target.value })} />
        <p className="muted">Drafted by {outline.model} (prompt {outline.prompt_version}). This is a draft: change anything.</p>
      </div>
      <h3 className="subhead">Beats ({outline.beats.length})</h3>
      <p className="hint">A beat is one step of the story. Edit any beat in place, or ask for a new version of one beat. Badges show the folktale sources a beat borrows from.</p>
      <ol className="beats">
        {outline.beats.map((b) => (
          <li key={b.n} id={`beat-${b.n}`} tabIndex={-1} aria-labelledby={`beat-${b.n}-title`}
            className={`plate beat${flashBeat === b.n ? ' flash' : ''}`}>
            <header className="card-head">
              <h4 id={`beat-${b.n}-title`}>Beat {b.n}</h4>
              {b.encounter_order != null && <span className="tag">Encounter {b.encounter_order}: meets {meets.get(b.encounter_order)}</span>}
              {b.intended_reaction && <span className="chip static">Reaction: {labelOf(tax.reactions, b.intended_reaction)}</span>}
            </header>
            <label htmlFor={`beat-${b.n}-summary`} className="sr-only">Beat {b.n} summary</label>
            <textarea id={`beat-${b.n}-summary`} rows={3} maxLength={3000} value={b.summary}
              onChange={(e) => setBeat(b.n, { summary: e.target.value })} />
            <p className="meta"><strong>In this beat:</strong> {b.character_ids.map((id) => names.get(id) ?? id).join(', ') || 'no named characters'}</p>
            {b.inspiration_refs.length > 0 && (
              <ul className="badges" aria-label={`Sources used in beat ${b.n}`}>
                {b.inspiration_refs.map((r) => <li key={r} className="badge">{refLabel(r, inspiration)}</li>)}
              </ul>
            )}
            <div className="regen">
              <label htmlFor={`beat-${b.n}-note`}>Note for a new version (optional)</label>
              <input id={`beat-${b.n}-note`} value={notes[b.n] ?? ''} maxLength={500} placeholder="e.g. make it happen at night"
                onChange={(e) => setNotes({ ...notes, [b.n]: e.target.value })} />
              <button onClick={() => onRegenerate(b.n, notes[b.n] ?? '')} disabled={!!busy} aria-label={`Regenerate this beat (beat ${b.n})`}>
                {busy === `beat-${b.n}` ? 'Rewriting…' : 'Regenerate this beat'}
              </button>
            </div>
          </li>
        ))}
      </ol>
    </>
  );
}
