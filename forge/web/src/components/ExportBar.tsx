import type { ChangeEvent } from 'react';
import { api } from '../api';
import { makeProject, parseProject, type Workspace } from '../logic';

type Props = {
  ws: Workspace;
  busy: string | null;
  run: (name: string, fn: () => Promise<string>) => void;
  load: (ws: Workspace) => void;
  say: (text: string, error?: boolean) => void;
};

function download(name: string, text: string, type: string) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const fileBase = (ws: Workspace) =>
  (ws.outline?.title ?? '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'archetype-forge';

export function ExportBar({ ws, busy, run, load, say }: Props) {
  const open = async (ev: ChangeEvent<HTMLInputElement>) => {
    const file = ev.target.files?.[0];
    ev.target.value = ''; // lets the writer open the same file again
    if (!file) return;
    const result = parseProject(await file.text());
    if (!result.ok) return say(result.error, true);
    const hasWork = ws.cast.length > 0 || ws.outline;
    if (hasWork && !confirm('Opening a project replaces the work in this tab. Export a project file first if you want to keep it. Open anyway?')) return;
    load(result.workspace);
    say([`Opened ${file.name}.`, ...result.warnings].join(' '), result.warnings.length > 0);
  };

  return (
    <div className="export-bar" role="group" aria-label="Save and open">
      <button disabled={!ws.outline || !!busy} onClick={() => run('markdown', async () => {
        download(`${fileBase(ws)}.md`, await api.exportMarkdown(ws.outline!, ws.fidelity, ws.originality), 'text/markdown');
        return 'Markdown file downloaded.';
      })}>Export Markdown</button>
      <button onClick={() => {
        download(`${fileBase(ws)}.forge.json`, JSON.stringify(makeProject(ws), null, 2), 'application/json');
        say('Project file downloaded.');
      }}>Export project file</button>
      <label className="button file-button">
        Open project file
        <input type="file" accept=".json,application/json" className="sr-only" onChange={open} />
      </label>
    </div>
  );
}
