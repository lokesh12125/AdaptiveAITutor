import { Plus, RotateCcw, X } from "lucide-react";
import { useApi } from "../../lib/hooks";
import type { RubricDefinition } from "../../lib/types";
import { Input } from "../ui/form";

/** Editable list of the key points a complete answer must contain. */
export function KeyPointsEditor({ value, onChange, max = 20 }: { value: string[]; onChange: (v: string[]) => void; max?: number }) {
  const update = (i: number, text: string) => onChange(value.map((p, j) => (j === i ? text : p)));
  return (
    <div className="space-y-2">
      {value.map((point, i) => (
        <div key={i} className="flex items-center gap-2">
          <span className="w-6 shrink-0 text-right font-mono text-xs text-muted">{i + 1}.</span>
          <Input value={point} onChange={(e) => update(i, e.target.value)} placeholder="e.g. Mutual exclusion: a resource is held by one process at a time"
            aria-label={`Key point ${i + 1}`} maxLength={300} />
          <button type="button" onClick={() => onChange(value.filter((_, j) => j !== i))} className="rounded-lg p-2 text-muted hover:bg-bad-soft hover:text-bad" aria-label={`Remove key point ${i + 1}`}>
            <X className="size-4" />
          </button>
        </div>
      ))}
      {value.length < max && (
        <button type="button" onClick={() => onChange([...value, ""])} className="ml-8 inline-flex items-center gap-1.5 text-sm font-semibold text-brand">
          <Plus className="size-4" /> Add key point
        </button>
      )}
    </div>
  );
}

/** Sliders for the seven rubric weights; shows each as a share of 100%. */
export function WeightsEditor({ value, onChange }: { value: Record<string, number>; onChange: (v: Record<string, number>) => void }) {
  const rubric = useApi<RubricDefinition>("/api/rubric");
  const criteria = rubric.data?.criteria ?? [];
  const total = criteria.reduce((s, c) => s + (value[c.key] ?? c.default_weight), 0);
  const reset = () => onChange(Object.fromEntries(criteria.map((c) => [c.key, c.default_weight])));
  if (!criteria.length) return <p className="text-sm text-muted">Loading rubric…</p>;
  return (
    <div>
      <ul className="space-y-3">
        {criteria.map((c) => {
          const w = value[c.key] ?? c.default_weight;
          return (
            <li key={c.key} className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 @xl:grid-cols-[11.25rem_1fr_4rem]">
              <label htmlFor={`w-${c.key}`} className="text-sm font-medium text-ink" title={c.description}>{c.label}</label>
              <span className="text-right font-mono text-sm text-muted @xl:order-last">{total ? Math.round((w / total) * 100) : 0}%</span>
              <input id={`w-${c.key}`} type="range" min={0} max={50} step={1} value={w}
                onChange={(e) => onChange({ ...value, [c.key]: Number(e.target.value) })}
                className="col-span-2 w-full accent-[var(--brand)] @xl:col-span-1" />
            </li>
          );
        })}
      </ul>
      <div className="mt-3 flex items-center justify-between text-xs text-muted">
        <span>{total === 0 ? <b className="text-bad">At least one criterion needs a weight.</b> : "Weights are rescaled to add up to 100%."}</span>
        <button type="button" onClick={reset} className="inline-flex items-center gap-1 font-semibold text-brand"><RotateCcw className="size-3.5" />Defaults</button>
      </div>
    </div>
  );
}
