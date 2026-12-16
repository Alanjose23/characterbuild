import type { OriginalityReport } from '../api';
import { pct } from '../logic';

type Props = { report: OriginalityReport | null; busy: string | null; onCheck: () => void };

// Links come from the server or an opened project file; only allow web links.
const safeUrl = (u: string) => (/^https?:\/\//i.test(u) ? u : null);

export function OriginalityPanel({ report, busy, onCheck }: Props) {
  return (
    <>
      <p className="hint">Looks for famous character names and for known stories with a similar plot.</p>
      <button onClick={onCheck} disabled={!!busy}>{busy === 'originality' ? 'Checking…' : 'Check originality'}</button>
      {report && (
        <>
          <p className={report.flagged ? 'verdict bad' : 'verdict ok'}>
            {report.flagged ? '⚠ Flagged: something here is close to existing work.' : '✓ Nothing flagged.'}
          </p>
          {!report.threshold_calibrated && (
            <p className="note"><strong>Not tuned yet.</strong> The similarity line ({pct(report.threshold)}) is a rough guess until it is tested on known copies and originals.</p>
          )}
          <h3 className="subhead">Name collisions</h3>
          {report.name_collisions.length ? (
            <ul>{report.name_collisions.map((c) => <li key={c.character_id}><strong>{c.name}</strong> is also {c.famous_as}.</li>)}</ul>
          ) : <p>None found.</p>}
          <h3 className="subhead">Nearest known works</h3>
          {report.nearest_known_works.length ? (
            <table className="fidelity">
              <caption className="sr-only">Nearest known works by plot similarity</caption>
              <thead><tr><th scope="col">Work</th><th scope="col">Similarity</th><th scope="col">Over the line ({pct(report.threshold)})?</th></tr></thead>
              <tbody>
                {report.nearest_known_works.map((w) => {
                  const url = safeUrl(w.source_url);
                  const over = w.similarity >= report.threshold;
                  return (
                    <tr key={w.title} className={over ? 'miss' : undefined}>
                      <th scope="row">{url ? <a href={url} target="_blank" rel="noreferrer">{w.title}</a> : w.title}</th>
                      <td>{pct(w.similarity)}</td>
                      <td>{over ? <span className="bad">⚠ Yes</span> : <span className="ok">No</span>}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          ) : <p>No reference works are loaded.</p>}
          {report.explanations.length > 0 && <>
            <h3 className="subhead">Why</h3>
            <ul>{report.explanations.map((x, i) => <li key={i}>{x}</li>)}</ul>
          </>}
        </>
      )}
    </>
  );
}
