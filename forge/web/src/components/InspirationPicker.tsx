import { useState, type FormEvent, type ReactNode } from 'react';
import { api, type InspirationItem, type InspirationKind } from '../api';
import { LIMITS } from '../logic';

type Props = { picked: InspirationItem[]; onChange: (items: InspirationItem[]) => void; say: (text: string, error?: boolean) => void };

const same = (a: InspirationItem, b: InspirationItem) => a.kind === b.kind && a.id === b.id;

export function InspirationPicker({ picked, onChange, say }: Props) {
  const [q, setQ] = useState('');
  const [kind, setKind] = useState<InspirationKind | ''>('');
  const [results, setResults] = useState<InspirationItem[] | null>(null);
  const [busy, setBusy] = useState(false);

  const search = async (ev: FormEvent) => {
    ev.preventDefault();
    setBusy(true);
    try {
      const found = await api.inspiration(q.trim(), kind);
      setResults(found);
      say(`${found.length} inspiration ${found.length === 1 ? 'source' : 'sources'} found.`);
    } catch (e) {
      say((e as Error).message, true);
    } finally {
      setBusy(false);
    }
  };
  const full = picked.length >= LIMITS.inspirationMax;

  return (
    <>
      <p className="note"><strong>Note:</strong> The Forge borrows the motif only, never a plot. Sacred stories are not offered.</p>
      <p className="hint">A motif is a small story element, like a talking animal or a magic slipper. A tale type is the pattern of a whole folktale. Pick up to {LIMITS.inspirationMax} to flavor your outline.</p>
      <p className="muted">Motifs and tale types: <a href="https://github.com/j-hagedorn/trilogy" target="_blank" rel="noreferrer">Trilogy dataset</a>, CC BY-SA 4.0. Each source shows its culture and collector.</p>
      <form className="search" onSubmit={search} role="search">
        <div>
          <label htmlFor="insp-q">Search motifs and tale types</label>
          <input id="insp-q" type="search" value={q} maxLength={100} placeholder="e.g. talking animal, glass slipper"
            onChange={(e) => setQ(e.target.value)} />
        </div>
        <div>
          <label htmlFor="insp-kind">Kind</label>
          <select id="insp-kind" value={kind} onChange={(e) => setKind(e.target.value as InspirationKind | '')}>
            <option value="">Both</option>
            <option value="motif">Motifs</option>
            <option value="tale_type">Tale types</option>
          </select>
        </div>
        <button type="submit" disabled={busy}>{busy ? 'Searching…' : 'Search'}</button>
      </form>

      <h3 className="subhead">Picked ({picked.length} of {LIMITS.inspirationMax})</h3>
      {picked.length ? (
        <ul className="sources">
          {picked.map((it) => (
            <SourceItem key={`${it.kind}:${it.id}`} it={it}>
              <button className="ghost" onClick={() => onChange(picked.filter((p) => !same(p, it)))} aria-label={`Remove: ${it.name}`}>Remove</button>
            </SourceItem>
          ))}
        </ul>
      ) : <p className="hint">Nothing picked. Inspiration is optional.</p>}

      {results && (
        <>
          <h3 className="subhead">Results</h3>
          {results.length === 0 ? <p className="hint">No matches. Try other words. (The inspiration library may not be built yet.)</p> : (
            <ul className="sources">
              {results.map((it) => {
                const isPicked = picked.some((p) => same(p, it));
                return (
                  <SourceItem key={`${it.kind}:${it.id}`} it={it}>
                    <button disabled={isPicked || full} onClick={() => onChange([...picked, it])} aria-label={`${isPicked ? 'Picked' : 'Pick'}: ${it.name}`}>
                      {isPicked ? 'Picked ✓' : 'Pick'}
                    </button>
                  </SourceItem>
                );
              })}
            </ul>
          )}
        </>
      )}
    </>
  );
}

function SourceItem({ it, children }: { it: InspirationItem; children: ReactNode }) {
  return (
    <li className="plate source">
      <div className="card-head">
        <div>
          <p className="eyebrow">{it.kind === 'motif' ? 'Motif' : 'Tale type'} {it.id}</p>
          <h4>{it.name}</h4>
        </div>
        {children}
      </div>
      {it.sources.length > 0 && (
        <ul className="attribution" aria-label={`Tales that use ${it.name}`}>
          {it.sources.slice(0, 5).map((s, i) => (
            <li key={i}>
              <cite>{s.title}</cite> — {s.culture || 'culture not recorded'}
              {s.collector ? `; collected by ${s.collector}` : <span className="muted">; collector not recorded</span>}
              {s.data_source && <span className="muted"> (source: {s.data_source})</span>}
            </li>
          ))}
          {it.sources.length > 5 && <li className="muted">and {it.sources.length - 5} more tales</li>}
        </ul>
      )}
    </li>
  );
}
