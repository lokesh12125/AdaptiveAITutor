import type { Difficulty, Verdict } from "./types";

export type Tone = "ok" | "warn" | "bad" | "info" | "brand" | "neutral";

export const VERDICTS: Record<Verdict, { label: string; tone: Tone; hint: string }> = {
  correct: { label: "Correct", tone: "ok", hint: "Accurate and covers the expected key points." },
  partially_correct: { label: "Partially correct", tone: "info", hint: "Some key points covered, others missing or weak." },
  incomplete: { label: "Incomplete", tone: "warn", hint: "What is written is right, but important points are missing." },
  incorrect: { label: "Incorrect", tone: "bad", hint: "The main claims are wrong. Capped at 30%." },
  irrelevant: { label: "Irrelevant", tone: "bad", hint: "Does not answer the question. Capped at 10%." },
  generic: { label: "Generic / vague", tone: "warn", hint: "Little concrete content. Capped at 40%." },
  copied: { label: "Copied", tone: "bad", hint: "Matches another text almost word for word." },
  invalid: { label: "Not a valid answer", tone: "bad", hint: "Not meaningful text. Scored 0." },
};

export const DIFFICULTY: Record<Difficulty, { label: string; tone: Tone }> = {
  easy: { label: "Easy", tone: "ok" },
  medium: { label: "Medium", tone: "warn" },
  hard: { label: "Hard", tone: "bad" },
};

export function percentTone(pct: number | null | undefined): Tone {
  if (pct === null || pct === undefined) return "neutral";
  if (pct >= 75) return "ok";
  if (pct >= 45) return "warn";
  return "bad";
}

export const toneText: Record<Tone, string> = {
  ok: "text-ok",
  warn: "text-warn",
  bad: "text-bad",
  info: "text-info",
  brand: "text-brand",
  neutral: "text-muted",
};

export const toneSoft: Record<Tone, string> = {
  ok: "bg-ok-soft text-ok",
  warn: "bg-warn-soft text-warn",
  bad: "bg-bad-soft text-bad",
  info: "bg-info-soft text-info",
  brand: "bg-brand-soft text-brand",
  neutral: "bg-surface-2 text-muted",
};

export const toneBar: Record<Tone, string> = {
  ok: "bg-ok-fill",
  warn: "bg-warn-fill",
  bad: "bg-bad-fill",
  info: "bg-info-fill",
  brand: "bg-brand",
  neutral: "bg-line-strong",
};

export function formatMarks(value: number | null | undefined, max?: number) {
  if (value === null || value === undefined) return "—";
  const v = Number.isInteger(value) ? value : value.toFixed(value * 10 % 1 === 0 ? 1 : 2);
  return max !== undefined ? `${v} / ${max}` : String(v);
}

export function formatDate(iso: string | null | undefined, withTime = true) {
  if (!iso) return "—";
  const date = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`);
  return date.toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  });
}

export function timeAgo(iso: string | null | undefined) {
  if (!iso) return "";
  const date = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`);
  const seconds = Math.round((Date.now() - date.getTime()) / 1000);
  if (seconds < 60) return "just now";
  const units: [number, string][] = [[60, "minute"], [3600, "hour"], [86400, "day"], [604800, "week"]];
  let label = "";
  for (let i = units.length - 1; i >= 0; i--) {
    const [size, name] = units[i];
    if (seconds >= size) {
      const n = Math.floor(seconds / size);
      label = `${n} ${name}${n > 1 ? "s" : ""} ago`;
      break;
    }
  }
  return label || formatDate(iso, false);
}

/** "1 answer", "3 answers". */
export function plural(n: number, word: string, pluralForm = `${word}s`) {
  return `${n} ${n === 1 ? word : pluralForm}`;
}

export function wordCount(text: string) {
  return (text.trim().match(/\S+/g) ?? []).length;
}

export function cx(...classes: (string | false | null | undefined)[]) {
  return classes.filter(Boolean).join(" ");
}
