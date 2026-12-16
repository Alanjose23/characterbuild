import {
  DndContext, KeyboardSensor, PointerSensor, closestCenter, useSensor, useSensors, type Announcements, type UniqueIdentifier,
} from '@dnd-kit/core';
import {
  SortableContext, arrayMove, horizontalListSortingStrategy, sortableKeyboardCoordinates, useSortable,
} from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import type { CastMember, Taxonomy } from '../api';
import { LIMITS, labelOf, newId, reducedMotion, type DraftEncounter, type Workspace } from '../logic';

type Props = {
  tax: Taxonomy;
  ws: Workspace;
  heroId: string;
  update: (patch: Partial<Workspace>) => void;
  say: (text: string) => void;
};

export function ArcPlanner({ tax, ws, heroId, update, say }: Props) {
  const { cast, skeleton, encounters } = ws;
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates, scrollBehavior: reducedMotion() ? 'auto' : 'smooth' }),
  );
  const others = cast.filter((c) => c.id !== heroId);
  const setEnc = (list: DraftEncounter[]) => update({ encounters: list });
  const pos = (id: UniqueIdentifier) => encounters.findIndex((e) => e.key === id) + 1;

  const move = (from: number, to: number, key: string, dir: 'left' | 'right') => {
    setEnc(arrayMove(encounters, from, to));
    say(`Encounter moved to position ${to + 1}.`);
    // React re-inserts the moved card, which drops focus; put it back on the same control.
    requestAnimationFrame(() => {
      const btn = document.getElementById(`${key}-${dir}`) as HTMLButtonElement | null;
      (btn && !btn.disabled ? btn : document.getElementById(`${key}-handle`))?.focus();
    });
  };
  const add = () => {
    const c = others[encounters.length % Math.max(others.length, 1)];
    setEnc([...encounters, {
      key: newId('e'), character_id: c?.id ?? '', archetype: c?.archetype ?? tax.archetypes[0].id,
      intended_reaction: '', phase: encounters.at(-1)?.phase ?? tax.phases[0]?.id ?? null,
    }]);
  };
  const announcements: Announcements = {
    onDragStart: ({ active }) => `Picked up encounter ${pos(active.id)}. Use the left and right arrow keys to move it.`,
    onDragOver: ({ over }) => (over ? `Over position ${pos(over.id)}.` : 'Not over a position.'),
    onDragEnd: ({ over }) => (over ? `Encounter dropped at position ${pos(over.id)}.` : 'Encounter dropped.'),
    onDragCancel: () => 'Move cancelled. The order did not change.',
  };

  return (
    <>
      <div className="arc-settings">
        <div>
          <label htmlFor="hero">Hero</label>
          <select id="hero" value={heroId} onChange={(e) => update({ heroId: e.target.value })} disabled={!cast.length}>
            {!cast.length && <option value="">Add characters first</option>}
            {cast.map((c) => <option key={c.id} value={c.id}>{c.name || 'Unnamed'}</option>)}
          </select>
        </div>
        <fieldset className="choice">
          <legend>Story skeleton</legend>
          {tax.skeletons.map((s) => (
            <label key={s.id} className="radio">
              <input type="radio" name="skeleton" value={s.id} checked={skeleton === s.id} onChange={() => update({ skeleton: s.id })} />
              <span><strong>{s.label}</strong> — {s.summary}</span>
            </label>
          ))}
        </fieldset>
      </div>
      <h3 className="subhead">Encounters ({encounters.length} of {LIMITS.encMax})</h3>
      <p className="hint">
        Plan {LIMITS.encMin} to {LIMITS.encMax} meetings for the hero, in story order from left to right. Drag a card by its
        handle (<span aria-hidden="true">⠿</span><span className="sr-only">the drag button</span>), or use the move buttons.
        {encounters.length > 2 && ' The row scrolls sideways.'}
      </p>
      <DndContext
        sensors={sensors}
        collisionDetection={closestCenter}
        accessibility={{ announcements }}
        onDragEnd={({ active, over }) => {
          if (over && active.id !== over.id) setEnc(arrayMove(encounters, pos(active.id) - 1, pos(over.id) - 1));
        }}
      >
        <SortableContext items={encounters.map((e) => e.key)} strategy={horizontalListSortingStrategy}>
          <ol className="encounters">
            {encounters.map((e, i) => (
              <EncounterCard
                key={e.key} e={e} n={i + 1} last={i === encounters.length - 1} tax={tax} others={others} skeleton={skeleton}
                onChange={(patch) => setEnc(encounters.map((x) => (x.key === e.key ? { ...x, ...patch } : x)))}
                onMove={(d) => move(i, i + d, e.key, d < 0 ? 'left' : 'right')}
                onRemove={() => { setEnc(encounters.filter((x) => x.key !== e.key)); say(`Encounter ${i + 1} removed.`); }}
              />
            ))}
          </ol>
        </SortableContext>
      </DndContext>
      <button onClick={add} disabled={encounters.length >= LIMITS.encMax}>Add encounter</button>
    </>
  );
}

type CardProps = {
  e: DraftEncounter; n: number; last: boolean; tax: Taxonomy; others: CastMember[]; skeleton: string;
  onChange: (patch: Partial<DraftEncounter>) => void; onMove: (d: -1 | 1) => void; onRemove: () => void;
};

function EncounterCard({ e, n, last, tax, others, skeleton, onChange, onMove, onRemove }: CardProps) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } =
    useSortable({ id: e.key, transition: reducedMotion() ? null : undefined });
  const arch = tax.archetypes.find((a) => a.id === e.archetype);
  const reaction = tax.reactions.find((r) => r.id === e.intended_reaction);
  const fid = (f: string) => `${e.key}-${f}`;
  return (
    <li ref={setNodeRef} style={{ transform: CSS.Transform.toString(transform), transition }}
      className={`plate encounter${isDragging ? ' lifted' : ''}`} aria-labelledby={fid('title')}>
      <header className="card-head">
        <button id={fid('handle')} ref={setActivatorNodeRef} {...listeners} {...attributes} className="ghost handle"
          aria-label={`Drag encounter ${n} to reorder`}><span aria-hidden="true">⠿</span></button>
        <div>
          <h4 id={fid('title')}>Encounter {n}</h4>
          <p className="chip-row">
            <span className="chip static"><span aria-hidden="true">{arch?.emblem} </span>{arch?.label ?? 'No archetype'}</span>
            <span className={`chip static${reaction ? ' reaction' : ' empty'}`}>
              <span className="sr-only">Reaction: </span>{reaction?.label ?? 'No reaction yet'}
            </span>
          </p>
        </div>
      </header>
      <label htmlFor={fid('who')}>The hero meets</label>
      <select id={fid('who')} value={e.character_id} onChange={(ev) => {
        const c = others.find((x) => x.id === ev.target.value);
        onChange({ character_id: ev.target.value, archetype: c?.archetype ?? e.archetype });
      }}>
        <option value="">Choose a character</option>
        {others.map((c) => <option key={c.id} value={c.id}>{c.name || 'Unnamed'} ({labelOf(tax.archetypes, c.archetype)})</option>)}
      </select>
      <label htmlFor={fid('arch')}>Archetype in this meeting</label>
      <select id={fid('arch')} value={e.archetype} onChange={(ev) => onChange({ archetype: ev.target.value })}>
        {tax.archetypes.map((a) => <option key={a.id} value={a.id}>{a.label}</option>)}
      </select>
      <fieldset className="chips">
        <legend>Hero’s reaction</legend>
        {tax.reactions.map((r) => (
          <label key={r.id} className="chip">
            <input type="radio" name={fid('reaction')} value={r.id} checked={e.intended_reaction === r.id}
              onChange={() => onChange({ intended_reaction: r.id })} />
            {r.label}
          </label>
        ))}
      </fieldset>
      <p className="hint">{reaction ? reaction.summary : 'Pick how the hero reacts.'}</p>
      {skeleton === 'campbell' && <>
        <label htmlFor={fid('phase')}>Phase</label>
        <select id={fid('phase')} value={e.phase ?? ''} onChange={(ev) => onChange({ phase: ev.target.value || null })}>
          <option value="">Choose a phase</option>
          {tax.phases.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
        </select>
      </>}
      <div className="row">
        <button id={fid('left')} onClick={() => onMove(-1)} disabled={n === 1} aria-label={`Move left: encounter ${n}`}>← Move left</button>
        <button id={fid('right')} onClick={() => onMove(1)} disabled={last} aria-label={`Move right: encounter ${n}`}>Move right →</button>
        <button className="ghost" onClick={onRemove} aria-label={`Remove encounter ${n}`}>Remove</button>
      </div>
    </li>
  );
}
