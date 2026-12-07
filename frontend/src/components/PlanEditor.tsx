/**
 * PlanEditor: editable, reorderable plan list.
 * Uses @dnd-kit for drag-and-drop.
 * Supports: inline text edit, delete step, add step, reorder.
 */
import { useState } from 'react';
import {
  DndContext,
  closestCenter,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  type DragEndEvent,
} from '@dnd-kit/core';
import {
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
  arrayMove,
} from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import { GripVertical, Trash2, Plus, Pencil, Check, X } from 'lucide-react';
import type { PlanStep } from '../types';

interface SortableStepProps {
  step: PlanStep;
  onEdit: (id: string, description: string) => void;
  onDelete: (id: string) => void;
}

function SortableStep({ step, onEdit, onDelete }: SortableStepProps) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(step.description);

  const { attributes, listeners, setNodeRef, transform, transition, isDragging } =
    useSortable({ id: step.id });

  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
    opacity: isDragging ? 0.5 : 1,
  };

  const commit = () => {
    if (draft.trim()) onEdit(step.id, draft.trim());
    setEditing(false);
  };

  const cancel = () => {
    setDraft(step.description);
    setEditing(false);
  };

  return (
    <li
      ref={setNodeRef}
      style={style}
      className="flex items-start gap-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 p-3 group"
    >
      {/* Drag handle */}
      <button
        {...attributes}
        {...listeners}
        className="mt-0.5 cursor-grab text-gray-400 hover:text-gray-600 dark:hover:text-gray-300 flex-shrink-0 focus:outline-none"
        aria-label="Drag to reorder"
      >
        <GripVertical className="h-4 w-4" />
      </button>

      {/* Step number */}
      <span className="mt-0.5 flex-shrink-0 w-5 text-xs font-medium text-gray-400">
        {step.order + 1}.
      </span>

      {/* Description / edit field */}
      <div className="flex-1 min-w-0">
        {editing ? (
          <div className="flex gap-2">
            <input
              autoFocus
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') commit();
                if (e.key === 'Escape') cancel();
              }}
              className="flex-1 rounded border border-blue-400 px-2 py-1 text-sm bg-white dark:bg-gray-700 dark:text-white focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
            <button onClick={commit} className="text-green-500 hover:text-green-700" aria-label="Save">
              <Check className="h-4 w-4" />
            </button>
            <button onClick={cancel} className="text-gray-400 hover:text-gray-600" aria-label="Cancel">
              <X className="h-4 w-4" />
            </button>
          </div>
        ) : (
          <span className="text-sm text-gray-700 dark:text-gray-200">{step.description}</span>
        )}

        {step.tool_hint && !editing && (
          <span className="mt-1 inline-block text-xs bg-gray-100 dark:bg-gray-700 text-gray-500 dark:text-gray-400 rounded px-1.5 py-0.5">
            tool: {step.tool_hint}
          </span>
        )}
        {step.depends_on.length > 0 && !editing && (
          <span className="ml-1 text-xs text-gray-400">
            (after {step.depends_on.join(', ')})
          </span>
        )}
      </div>

      {/* Actions */}
      <div className="flex gap-1 opacity-0 group-hover:opacity-100 transition-opacity flex-shrink-0">
        {!editing && (
          <button
            onClick={() => { setDraft(step.description); setEditing(true); }}
            className="text-gray-400 hover:text-blue-500"
            aria-label="Edit step"
          >
            <Pencil className="h-3.5 w-3.5" />
          </button>
        )}
        <button
          onClick={() => onDelete(step.id)}
          className="text-gray-400 hover:text-red-500"
          aria-label="Delete step"
        >
          <Trash2 className="h-3.5 w-3.5" />
        </button>
      </div>
    </li>
  );
}

interface Props {
  steps: PlanStep[];
  onChange: (steps: PlanStep[]) => void;
}

export function PlanEditor({ steps, onChange }: Props) {
  const sensors = useSensors(
    useSensor(PointerSensor),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );

  const handleDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;
    if (!over || active.id === over.id) return;
    const oldIndex = steps.findIndex((s) => s.id === active.id);
    const newIndex = steps.findIndex((s) => s.id === over.id);
    const reordered = arrayMove(steps, oldIndex, newIndex).map((s, i) => ({
      ...s,
      order: i,
    }));
    onChange(reordered);
  };

  const handleEdit = (id: string, description: string) => {
    onChange(steps.map((s) => (s.id === id ? { ...s, description } : s)));
  };

  const handleDelete = (id: string) => {
    const remaining = steps
      .filter((s) => s.id !== id)
      .map((s, i) => ({ ...s, order: i }));
    onChange(remaining);
  };

  const handleAdd = () => {
    const newId = `step_${steps.length + 1}`;
    onChange([
      ...steps,
      { id: newId, description: 'New step', tool_hint: null, depends_on: [], order: steps.length },
    ]);
  };

  return (
    <div className="space-y-3">
      <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={handleDragEnd}>
        <SortableContext items={steps.map((s) => s.id)} strategy={verticalListSortingStrategy}>
          <ul className="space-y-2">
            {steps.map((step) => (
              <SortableStep
                key={step.id}
                step={step}
                onEdit={handleEdit}
                onDelete={handleDelete}
              />
            ))}
          </ul>
        </SortableContext>
      </DndContext>

      <button
        type="button"
        onClick={handleAdd}
        className="flex items-center gap-2 text-sm text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-200"
      >
        <Plus className="h-4 w-4" />
        Add step
      </button>
    </div>
  );
}
