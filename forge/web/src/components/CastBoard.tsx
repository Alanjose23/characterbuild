import { useState, type ReactNode } from 'react';
import {
  DndContext, DragOverlay, KeyboardSensor, PointerSensor, pointerWithin, rectIntersection, useDraggable, useDroppable, useSensor,
  useSensors, type Active, type Announcements, type CollisionDetection, type KeyboardCoordinateGetter,
} from '@dnd-kit/core';
import type { CastMember, TaxItem, Taxonomy } from '../api';
import { LIMITS, labelOf, newCastMember, reducedMotion } from '../logic';

// Arrow keys jump a lifted card onto the board (Down/Right) or back to its place (Up/Left), not 25 px per press.
const jumpToBoard: KeyboardCoordinateGetter = (event, { context }) => {
  const to = ['ArrowDown', 'ArrowRight'].includes(event.code) ? document.getElementById('cast-board')
    : ['ArrowUp', 'ArrowLeft'].includes(event.code) ? context.activeNode : null;
  const r = to?.getBoundingClientRect();
  return r && { x: r.left + 16, y: r.top + 16 };
};

// A drop counts when the pointer is on the board or the lifted card touches it (keyboard drags have no pointer).
const onBoard: CollisionDetection = (args) => {
  const hits = pointerWithin(args);
  return hits.length ? hits : rectIntersection(args);
};

const SHEET: [keyof CastMember, string][] = [
  ['desire', 'Desire (what they want)'],
  ['wound', 'Wound (an old hurt)'],
  ['persona', 'Persona (the public mask)'],
  ['shadow_trait', 'Shadow trait (what they hide)'],
  ['contradiction', 'Contradiction (how the mask and the shadow pull against each other)'],
];

type Props = { tax: Taxonomy; cast: CastMember[]; heroId: string; onChange: (cast: CastMember[]) => void };

export function CastBoard({ tax, cast, heroId, onChange }: Props) {
  const [dragging, setDragging] = useState<TaxItem | null>(null);
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(KeyboardSensor, { coordinateGetter: jumpToBoard, scrollBehavior: reducedMotion() ? 'auto' : 'smooth' }),
  );
  const full = cast.length >= LIMITS.castMax;
  const add = (a: TaxItem) => { if (!full) onChange([...cast, newCastMember(a)]); };
  const nameOf = (active: Active) => (active.data.current?.archetype as TaxItem | undefined)?.label ?? 'card';
  const announcements: Announcements = {
    onDragStart: ({ active }) =>
      `Picked up ${nameOf(active)}. Press the down arrow to move it onto the cast board, then press space to drop it. Press escape to cancel.`,
    onDragOver: ({ active, over }) => `${nameOf(active)} is ${over ? '' : 'not '}over the cast board.`,
    onDragEnd: ({ active, over }) => (over ? `${nameOf(active)} added to the cast.` : `${nameOf(active)} was not added.`),
    onDragCancel: ({ active }) => `Stopped moving ${nameOf(active)}. Nothing was added.`,
  };

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={onBoard}
      accessibility={{ announcements }}
      onDragStart={({ active }) => setDragging(active.data.current?.archetype ?? null)}
      onDragCancel={() => setDragging(null)}
      onDragEnd={({ active, over }) => {
        setDragging(null);
        if (over?.id === 'board') add(active.data.current?.archetype);
      }}
    >
      <h3 className="subhead">Archetype cards</h3>
      <p className="hint">
        An archetype is a familiar kind of character, like the Hero or the Trickster. Drag a card onto your cast below, or use
        its “Add to cast” button. You need {LIMITS.castMin} to {LIMITS.castMax} characters.
      </p>
      <ul className="palette">
        {tax.archetypes.map((a) => <PaletteCard key={a.id} a={a} full={full} onAdd={() => add(a)} />)}
      </ul>
      <Board count={cast.length}>
        {cast.map((c) => (
          <CastCard
            key={c.id}
            c={c}
            tax={tax}
            isHero={c.id === heroId}
            onChange={(next) => onChange(cast.map((x) => (x.id === c.id ? next : x)))}
            onRemove={() => onChange(cast.filter((x) => x.id !== c.id))}
          />
        ))}
      </Board>
      <DragOverlay dropAnimation={reducedMotion() ? null : undefined}>{dragging && (
        <div className="plate palette-card overlay" aria-hidden="true">
          <span className="emblem">{dragging.emblem}</span><h4>{dragging.label}</h4><p>{dragging.summary}</p>
        </div>
      )}</DragOverlay>
    </DndContext>
  );
}

function PaletteCard({ a, full, onAdd }: { a: TaxItem; full: boolean; onAdd: () => void }) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, isDragging } =
    useDraggable({ id: `palette-${a.id}`, data: { archetype: a }, disabled: full });
  return (
    <li ref={setNodeRef} className={`plate palette-card${isDragging ? ' lifted' : ''}`}>
      <span className="emblem" aria-hidden="true">{a.emblem}</span>
      <h4>{a.label}</h4>
      <p>{a.summary}</p>
      <div className="row">
        <button ref={setActivatorNodeRef} {...listeners} {...attributes} className="ghost" aria-label={`Drag ${a.label} onto the cast board`}>
          <span aria-hidden="true">⠿</span> Drag
        </button>
        <button onClick={onAdd} disabled={full} aria-label={`Add to cast: ${a.label}`}>Add to cast</button>
      </div>
    </li>
  );
}

function Board({ count, children }: { count: number; children: ReactNode }) {
  const { setNodeRef, isOver } = useDroppable({ id: 'board' });
  return (
    <section ref={setNodeRef} id="cast-board" className={`board${isOver ? ' over' : ''}`} aria-label="Your cast">
      <h3 className="subhead">Your cast ({count} of {LIMITS.castMax}){isOver && ' — drop to add'}</h3>
      {count === 0 ? <p className="hint empty-board">No characters yet. Drop an archetype card here to begin.</p> : <ul className="cast">{children}</ul>}
    </section>
  );
}

type CardProps = { c: CastMember; tax: Taxonomy; isHero: boolean; onChange: (c: CastMember) => void; onRemove: () => void };

function CastCard({ c, tax, isHero, onChange, onRemove }: CardProps) {
  const arch = tax.archetypes.find((a) => a.id === c.archetype);
  const set = (patch: Partial<CastMember>) => onChange({ ...c, ...patch });
  const fid = (f: string) => `${c.id}-${f}`;
  const filled = [...SHEET.map(([f]) => c[f] as string), c.relationships.join('')].filter((x) => x.trim()).length;
  return (
    <li className="plate cast-card">
      <header className="card-head">
        <span className="emblem large" aria-hidden="true">{arch?.emblem}</span>
        <div>
          <p className="eyebrow">{labelOf(tax.archetypes, c.archetype)}</p>
          <h4>{c.name || 'Unnamed'}</h4>
          {isHero && <span className="tag below">Hero of the story</span>}
        </div>
        <button className="ghost" onClick={onRemove} aria-label={`Remove ${c.name || 'this character'} from cast`}>Remove</button>
      </header>
      <label htmlFor={fid('name')}>Name</label>
      <input id={fid('name')} value={c.name} maxLength={80} onChange={(e) => set({ name: e.target.value })} />
      <label htmlFor={fid('function')}>Plot function (their job in the plot)</label>
      <select id={fid('function')} value={c.function} onChange={(e) => set({ function: e.target.value })}>
        {tax.functions.map((f) => <option key={f.id} value={f.id}>{f.label} — {f.summary}</option>)}
      </select>
      <details className="sheet">
        <summary>Character sheet <span className="count">({filled} of {SHEET.length + 1} filled)</span></summary>
        {SHEET.map(([field, label]) => (
          <div key={field}>
            <label htmlFor={fid(field)}>{label}</label>
            <textarea id={fid(field)} rows={2} maxLength={2000} value={c[field] as string}
              onChange={(e) => set({ [field]: e.target.value })} />
          </div>
        ))}
        <label htmlFor={fid('rel')}>Relationships (one per line, up to {LIMITS.relationshipsMax})</label>
        <textarea id={fid('rel')} rows={3} value={c.relationships.join('\n')} placeholder="Owes the ferryman a debt"
          onChange={(e) => set({ relationships: e.target.value.split('\n') })} />
      </details>
    </li>
  );
}
