import { useState } from 'react';
import type { FidelityReport, Health, Outline, Taxonomy } from '../api';
import { fidelityRows, labelOf, pct, readerChoices, type FidelityRow, type Workspace } from '../logic';

type Props = {
  outline: Outline;
  report: FidelityReport | null;
  revision: Workspace['revision'];
  stale: boolean;
  tax: Taxonomy;
  health: Health | null;
  busy: string | null;
  onCheck: (analyzerModel?: string) => void;
  onRevise: () => void;
  onJump: (n: number) => void;
};

export function FidelityPanel({ outline, report, revision, stale, tax, health, busy, onCheck, onRevise, onJump }: Props) {
  const choices = readerChoices(health);
  const [reader, setReader] = useState('');
  const rows = report && fidelityRows(outline, report);
  const misses = report ? report.missed_archetypes.length + report.missed_reactions.length : 0;
  return (
    <>
      <p className="hint">
        <strong>Fidelity</strong> means how closely the outline follows your plan. A second model, the reader, reads the outline
        without seeing your archetype labels. It says which archetypes and reactions it notices, and the Forge compares that with your plan.
      </p>
      {choices.length > 0 && (
        <fieldset className="choice">
          <legend>Who reads the outline</legend>
          {choices.map((c) => (
            <label key={c.model} className="radio">
              <input type="radio" name="reader" value={c.model} checked={(reader || choices[0].model) === c.model}
                onChange={() => setReader(c.model)} />
              <span>{c.label}</span>
            </label>
          ))}
        </fieldset>
      )}
      <div className="row">
        <button onClick={() => onCheck(reader || undefined)} disabled={!!busy}>{busy === 'check' ? 'Checking…' : 'Check'}</button>
      </div>
      {stale && !report && <p className="note">The outline changed since the last check. Check again.</p>}
      {report && rows && (
        <>
          <dl className="scores">
            <div><dt>Overall fidelity</dt><dd>{pct(report.fidelity_score)}</dd></div>
            <div><dt>Characters read as planned</dt><dd>{pct(report.archetype_fidelity)}</dd></div>
            <div><dt>Reactions read as planned</dt><dd>{pct(report.reaction_fidelity)}</dd></div>
          </dl>
          <p className="muted">
            This report was read by <strong>{report.analyzer_model}</strong>
            {health?.open_model && report.analyzer_model === health.open_model ? ', the small open model (a second opinion).' : '.'}
          </p>
          <RowTable caption="Characters: planned archetype vs. what the reader saw" rows={rows.characters}
            label={(id) => labelOf(tax.archetypes, id)} onJump={onJump} />
          <RowTable caption="Encounters: planned reaction vs. what the reader saw" rows={rows.encounters}
            label={(id) => labelOf(tax.reactions, id)} onJump={onJump} />
          {report.unexpected_archetypes.length > 0 && (
            <p><strong>Also seen, not planned:</strong> {report.unexpected_archetypes.map((a) => labelOf(tax.archetypes, a)).join(', ')}</p>
          )}
          {report.notes.length > 0 && <>
            <h3 className="subhead">Notes</h3>
            <ul>{report.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
          </>}
          <button onClick={onRevise} disabled={!!busy || misses === 0}>
            {busy === 'revise' ? 'Revising…' : misses ? 'Revise misses' : 'Nothing to revise'}
          </button>
          <p className="hint">Rewrites only the beats tied to a miss, then checks again (up to 2 rounds).</p>
        </>
      )}
      {revision && (
        <div className="rounds">
          <h3 className="subhead">Revision rounds</h3>
          {revision.rounds.length === 0 ? <p>No beats needed rewriting.</p> : (
            <ol>
              {revision.rounds.map((r, i) => (
                <li key={r.round}>
                  Round {r.round}: {pct(i ? revision.rounds[i - 1].fidelity_score : revision.start)} → {pct(r.fidelity_score)}.
                  {' '}Rewrote beat{r.revised_beats.length === 1 ? '' : 's'} {r.revised_beats.join(', ')}.
                </li>
              ))}
            </ol>
          )}
          {report && <p>The Forge kept the best version: {pct(report.fidelity_score)} fidelity.</p>}
        </div>
      )}
    </>
  );
}

type TableProps = { caption: string; rows: FidelityRow[]; label: (id: string) => string; onJump: (n: number) => void };

function RowTable({ caption, rows, label, onJump }: TableProps) {
  return (
    <table className="fidelity">
      <caption>{caption}</caption>
      <thead><tr><th scope="col">Who</th><th scope="col">Planned</th><th scope="col">Seen</th><th scope="col">Result</th></tr></thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.key} className={r.ok === false ? 'miss' : undefined}>
            <th scope="row">{r.who}</th>
            <td>{label(r.intended)}</td>
            <td>{r.detected.map(label).join(', ') || 'nothing clear'}</td>
            <td>
              {r.ok ? <span className="ok">✓ Match</span> : r.ok === false ? <span className="bad">✗ Miss</span> : <span className="muted">– Not checked</span>}
              {r.ok === false && (r.beats.length ? <span className="where">{r.beats.map((n) => (
                <button key={n} className="link" onClick={() => onJump(n)} aria-label={`Beat ${n}: go to the beat`}>Beat {n}</button>
              ))}</span> : <span className="where muted">No beat shows it yet</span>)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
