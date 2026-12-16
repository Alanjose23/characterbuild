import type { Health } from '../api';

export function LimitsNote({ health }: { health: Health | null }) {
  return (
    <footer className="limits">
      <h2>About these results</h2>
      <ul>
        <li>Outlines are drafts. You own and edit the result. The tool doesn’t judge literary quality.</li>
        <li>Archetypes are a lens to think with, not a recipe.</li>
        <li>Not in scope: content about real people, copyrighted characters, or imitating a named living author’s style.</li>
        <li>Cultural sources keep their attribution. Nothing sacred is offered as inspiration.</li>
        <li><strong>Privacy:</strong> Nothing you type is saved on our server. Your work lives in this browser tab. Export a project file to keep it.</li>
      </ul>
      {health && (
        <p className="muted">
          Writer model: {health.generator_model}. Reader model: {health.analyzer_model}.
          {health.provider === 'fake' && ' Test mode: answers come from a stand-in, not a real model.'}
        </p>
      )}
    </footer>
  );
}
