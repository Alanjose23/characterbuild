import { Component, useEffect, useRef, useState, type ReactNode } from 'react';
import { api, type Health, type Taxonomy } from './api';
import { buildSpec, pct, pickHero, validateSpec, type Workspace } from './logic';
import { useWorkspace } from './useWorkspace';
import { CastBoard } from './components/CastBoard';
import { ArcPlanner } from './components/ArcPlanner';
import { InspirationPicker } from './components/InspirationPicker';
import { OutlineEditor } from './components/OutlineEditor';
import { FidelityPanel } from './components/FidelityPanel';
import { OriginalityPanel } from './components/OriginalityPanel';
import { ExportBar } from './components/ExportBar';
import { LimitsNote } from './components/LimitsNote';

export function App() {
  const [ws, update, replace] = useWorkspace();
  const [tax, setTax] = useState<Taxonomy | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [status, setStatus] = useState({ text: '', error: false });
  const [busy, setBusy] = useState<string | null>(null);
  const [flashBeat, setFlashBeat] = useState<number | null>(null);
  const flashTimer = useRef<number>(undefined);
  const [opened, setOpened] = useState(0); // remounts the error boundary when a project file is opened

  const say = (text: string, error = false) => setStatus({ text, error });
  useEffect(() => {
    api.taxonomy().then(setTax, (e: Error) => say(e.message, true));
    api.health().then(setHealth, () => {});
  }, []);

  const run = async (name: string, fn: () => Promise<string>) => {
    if (busy) return;
    setBusy(name);
    say('Working… this can take a little while.');
    try {
      say(await fn());
    } catch (e) {
      say((e as Error).message, true);
    } finally {
      setBusy(null);
    }
  };

  const heroId = pickHero(ws.cast, ws.heroId);
  const spec = buildSpec(ws);
  const problems = validateSpec(spec, tax ?? undefined);
  const outline = ws.outline;

  // Any change to the outline text makes old check results wrong, so drop them (and say so in the panel).
  const changeOutline = (edit: (o: NonNullable<Workspace['outline']>) => NonNullable<Workspace['outline']>) =>
    update((cur) => cur.outline ? {
      outline: edit(cur.outline), fidelity: null, originality: null, revision: null,
      stale: cur.stale || !!(cur.fidelity || cur.originality),
    } : {});

  const openProject = async (next: Workspace) => {
    replace(next);
    setOpened((n) => n + 1);
    // Project files keep only inspiration ids; fetch names, cultures and collectors again.
    const found = await Promise.all(next.inspiration.map((it) => api.inspiration(it.id, it.kind)
      .then((list) => list.find((x) => x.kind === it.kind && x.id === it.id), () => undefined)));
    update((cur) => ({
      inspiration: cur.inspiration.map((it) => found.find((f) => f && f.kind === it.kind && f.id === it.id) ?? it),
    }));
  };

  const generate = (withSheets: boolean) => run('generate', async () => {
    let s = spec;
    if (withSheets) {
      const { cast } = await api.expand(spec);
      update({ cast });
      s = { ...spec, cast };
    }
    const next = await api.outline(s);
    update({ outline: next, fidelity: null, originality: null, revision: null, stale: false });
    return `Outline ready: ${next.beats.length} beats.`;
  });

  const jumpToBeat = (n: number) => {
    const el = document.getElementById(`beat-${n}`);
    el?.scrollIntoView({ block: 'center' }); // smooth only when the writer allows motion (see CSS)
    el?.focus({ preventScroll: true });
    setFlashBeat(n);
    clearTimeout(flashTimer.current);
    flashTimer.current = window.setTimeout(() => setFlashBeat(null), 2000);
  };

  return (
    <>
      <a className="skip" href="#main">Skip to the workshop</a>
      <header className="masthead">
        <div>
          <h1>Archetype Forge</h1>
          <p>Build a cast, plan the hero’s path, and draft an outline you can shape.</p>
        </div>
        <ExportBar ws={ws} busy={busy} run={run} load={openProject} say={say} />
      </header>
      <div className={`status${status.error ? ' error' : ''}`} role="status" aria-live="polite">
        {status.text && <>{status.error && <strong>Problem: </strong>}{status.text}</>}
      </div>

      <main id="main">
        <ErrorBoundary key={opened}>
        {!tax ? <p>Loading the archetype cards…</p> : <>
          <section aria-labelledby="s-cast">
            <h2 id="s-cast">1. Cast board</h2>
            <label htmlFor="premise">Your story idea in one line (optional)</label>
            <input id="premise" value={ws.premise} maxLength={2000} placeholder="A lighthouse keeper finds a map in a bottle"
              onChange={(e) => update({ premise: e.target.value })} />
            <CastBoard tax={tax} cast={ws.cast} heroId={heroId} onChange={(cast) => update({ cast })} />
          </section>

          <section aria-labelledby="s-arc">
            <h2 id="s-arc">2. Arc planner</h2>
            <ArcPlanner tax={tax} ws={ws} heroId={heroId} update={update} say={say} />
          </section>

          <section aria-labelledby="s-insp">
            <h2 id="s-insp">3. Inspiration (optional)</h2>
            <InspirationPicker picked={ws.inspiration} onChange={(inspiration) => update({ inspiration })} say={say} />
          </section>

          <section aria-labelledby="s-gen">
            <h2 id="s-gen">4. Generate</h2>
            {problems.length > 0 ? (
              <div className="note">
                <p><strong>Before you generate, fix these:</strong></p>
                <ul>{problems.map((p) => <li key={p}>{p}</li>)}</ul>
              </div>
            ) : <p className="hint">Ready. “Generate” fills the empty parts of each character sheet, then drafts 12 to 20 beats. Your own text is kept.</p>}
            <div className="row">
              <button className="primary" disabled={problems.length > 0 || !!busy} onClick={() => generate(true)}>
                {busy === 'generate' ? 'Generating…' : 'Generate'}
              </button>
              <button disabled={problems.length > 0 || !!busy} onClick={() => generate(false)}>
                {outline ? 'Redraft outline only' : 'Draft outline only'}
              </button>
            </div>
            <p className="hint">
              {outline ? 'You can edit the filled-in sheets on the cast board, then choose “Redraft outline only”. It keeps the sheets as they are.'
                : '“Draft outline only” skips filling the sheets and uses them as they are.'}
            </p>
          </section>

          {outline && <>
            <section aria-labelledby="s-outline">
              <h2 id="s-outline">5. Outline</h2>
              <OutlineEditor outline={outline} tax={tax} inspiration={ws.inspiration} flashBeat={flashBeat} busy={busy}
                onChange={(o) => changeOutline(() => o)}
                onRegenerate={(n, note) => run(`beat-${n}`, async () => {
                  const beat = await api.beat(outline, n, note);
                  changeOutline((o) => ({ ...o, beats: o.beats.map((b) => (b.n === n ? beat : b)) }));
                  return `Beat ${n} rewritten.`;
                })} />
            </section>

            <section aria-labelledby="s-fid">
              <h2 id="s-fid">6. Fidelity check: does the outline follow your plan?</h2>
              <FidelityPanel outline={outline} report={ws.fidelity} revision={ws.revision} stale={ws.stale} tax={tax} health={health}
                busy={busy} onJump={jumpToBeat}
                onCheck={(model) => run('check', async () => {
                  const fidelity = await api.check(outline, model);
                  update({ fidelity, revision: null, stale: false });
                  const misses = fidelity.missed_archetypes.length + fidelity.missed_reactions.length;
                  return `Check finished: ${pct(fidelity.fidelity_score)} fidelity, ${misses} ${misses === 1 ? 'miss' : 'misses'} (read by ${fidelity.analyzer_model}).`;
                })}
                onRevise={() => run('revise', async () => {
                  const start = ws.fidelity!.fidelity_score;
                  const r = await api.revise(outline, ws.fidelity!);
                  // revise brings a fresh fidelity report; originality was measured on the old text
                  update({ outline: r.outline, fidelity: r.report, originality: null, revision: { start, rounds: r.rounds }, stale: false });
                  return `Revision finished: ${pct(start)} before, ${pct(r.report.fidelity_score)} now.`;
                })} />
            </section>

            <section aria-labelledby="s-orig">
              <h2 id="s-orig">7. Originality check</h2>
              <OriginalityPanel report={ws.originality} busy={busy}
                onCheck={() => run('originality', async () => {
                  const originality = await api.originality(outline);
                  update({ originality });
                  return originality.flagged ? 'Originality check finished: something was flagged.' : 'Originality check finished: nothing flagged.';
                })} />
            </section>
          </>}
        </>}
        </ErrorBoundary>
      </main>
      <LimitsNote health={health} />
    </>
  );
}

// Keeps a damaged project from blanking the page; the Export bar lives outside it and keeps working.
class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="note" role="alert">
        <p><strong>Something in this project couldn’t be shown.</strong></p>
        <p>Use “Export project file” above to keep your work. Then open another project file, or open the Forge in a new tab to start fresh.</p>
      </div>
    );
  }
}
