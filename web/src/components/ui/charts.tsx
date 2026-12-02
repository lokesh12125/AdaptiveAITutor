import { cx, percentTone, toneBar, type Tone } from "../../lib/format";

const strokeVar: Record<Tone, string> = {
  ok: "var(--ok-fill)", warn: "var(--warn-fill)", bad: "var(--bad-fill)", info: "var(--info-fill)", brand: "var(--brand)", neutral: "var(--line-strong)",
};

/** Circular score gauge. */
export function ScoreRing({ percent, size = 148, label, sublabel }: { percent: number; size?: number; label: string; sublabel?: string }) {
  const stroke = size * 0.085;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const clamped = Math.max(0, Math.min(100, percent));
  const tone = percentTone(clamped);
  return (
    <div className="relative inline-grid shrink-0 place-items-center" style={{ width: `${size / 16}rem`, height: `${size / 16}rem` }}>
      <svg width="100%" height="100%" viewBox={`0 0 ${size} ${size}`} className="-rotate-90" aria-hidden>
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke="var(--line)" strokeWidth={stroke} />
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke={strokeVar[tone]} strokeWidth={stroke}
          strokeLinecap="round" strokeDasharray={circumference} strokeDashoffset={circumference * (1 - clamped / 100)}
          style={{ transition: "stroke-dashoffset 900ms cubic-bezier(.2,.8,.2,1)" }} />
      </svg>
      <div className="absolute inset-0 grid place-items-center text-center">
        <div>
          <div className="text-3xl font-extrabold tracking-tight text-ink">{label}</div>
          {sublabel && <div className="text-xs font-medium text-muted">{sublabel}</div>}
        </div>
      </div>
      <span className="sr-only">{`Score ${clamped.toFixed(0)} percent`}</span>
    </div>
  );
}

/** Horizontal meter with a 0–max scale. */
export function Meter({ value, max = 10, tone, className, label }: { value: number; max?: number; tone?: Tone; className?: string; label?: string }) {
  const pct = Math.max(0, Math.min(100, (value / max) * 100));
  return (
    <div className={cx("h-2 w-full overflow-hidden rounded-full bg-surface-2", className)} role="meter" aria-valuemin={0}
      aria-valuemax={max} aria-valuenow={value} aria-label={label}>
      <div className={cx("h-full rounded-full transition-[width] duration-700", toneBar[tone ?? percentTone(pct)])} style={{ width: `${pct}%` }} />
    </div>
  );
}

/** Simple line chart for a series of percentages. */
export function Sparkline({ values, height = 56 }: { values: number[]; height?: number }) {
  if (values.length < 2) return <p className="text-sm text-muted">Not enough data yet.</p>;
  const width = 320;
  const step = width / (values.length - 1);
  const points = values.map((v, i) => `${i * step},${height - (Math.max(0, Math.min(100, v)) / 100) * (height - 6) - 3}`);
  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="h-14 w-full" preserveAspectRatio="none" aria-label="Score trend">
      <defs>
        <linearGradient id="spark" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="var(--brand)" stopOpacity="0.35" />
          <stop offset="1" stopColor="var(--brand)" stopOpacity="0" />
        </linearGradient>
      </defs>
      <polygon points={`0,${height} ${points.join(" ")} ${width},${height}`} fill="url(#spark)" />
      <polyline points={points.join(" ")} fill="none" stroke="var(--brand)" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

/** Stacked bar showing shares of categories. */
export function StackedBar({ parts }: { parts: { label: string; value: number; tone: Tone }[] }) {
  const total = parts.reduce((s, p) => s + p.value, 0);
  if (!total) return <p className="text-sm text-muted">No data yet.</p>;
  return (
    <div>
      <div className="flex h-3 w-full overflow-hidden rounded-full bg-surface-2">
        {parts.filter((p) => p.value).map((p) => (
          <div key={p.label} className={toneBar[p.tone]} style={{ width: `${(p.value / total) * 100}%` }} title={`${p.label}: ${p.value}`} />
        ))}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-muted">
        {parts.filter((p) => p.value).map((p) => (
          <li key={p.label} className="flex items-center gap-1.5">
            <span className={cx("size-2.5 rounded-full", toneBar[p.tone])} />
            {p.label} <span className="font-semibold text-ink">{p.value}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
