import { useEffect, useState } from 'react';
import { emptyWorkspace, type Workspace } from './logic';

// sessionStorage on purpose: work lives only in this tab, never in localStorage or on the server.
const KEY = 'archetype-forge-workspace';

function load(): Workspace {
  try {
    const saved = sessionStorage.getItem(KEY);
    return saved ? { ...emptyWorkspace(), ...JSON.parse(saved) } : emptyWorkspace();
  } catch {
    return emptyWorkspace();
  }
}

export type Update = (patch: Partial<Workspace> | ((ws: Workspace) => Partial<Workspace>)) => void;

export function useWorkspace(): [Workspace, Update, (ws: Workspace) => void] {
  const [ws, setWs] = useState(load);
  useEffect(() => {
    try {
      sessionStorage.setItem(KEY, JSON.stringify(ws));
    } catch {
      // Storage full or blocked: the work still lives in memory; the writer can export a project file.
    }
  }, [ws]);
  const update: Update = (patch) => setWs((prev) => ({ ...prev, ...(typeof patch === 'function' ? patch(prev) : patch) }));
  return [ws, update, setWs];
}
