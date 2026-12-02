import { CheckCircle2, Loader2, Send } from "lucide-react";
import { useEffect, useState } from "react";
import { DRAFT_PREFIX, readDraft } from "../../lib/drafts";
import { cx, wordCount } from "../../lib/format";
import { Button } from "../ui/primitives";

export const MAX_ANSWER_CHARS = 8000;
export const MIN_ANSWER_WORDS = 3;

const STEPS = [
  "Checking the answer is on topic and original",
  "Grading on seven criteria (three independent passes)",
  "Verifying every quoted piece of evidence",
  "Writing feedback and the model answer",
];

/** Shows the grading pipeline's stages while the request runs. */
export function GradingProgress() {
  const [step, setStep] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), 3500);
    return () => clearInterval(timer);
  }, []);
  return (
    <div className="card p-6" role="status" aria-live="polite">
      <p className="font-semibold text-ink">Evaluating your answer…</p>
      <p className="mt-0.5 text-sm text-muted">This usually takes 10–30 seconds.</p>
      <ol className="mt-5 space-y-3">
        {STEPS.map((label, i) => (
          <li key={label} className={cx("flex items-center gap-3 text-sm transition", i > step ? "text-muted/60" : "text-ink")}>
            {i < step ? <CheckCircle2 className="size-[1.125rem] text-ok" /> : i === step
              ? <Loader2 className="size-[1.125rem] animate-spin text-brand" />
              : <span className="size-[1.125rem] rounded-full border-2 border-line" />}
            {label}
          </li>
        ))}
      </ol>
    </div>
  );
}

export function AnswerComposer({ onSubmit, pending, disabled, disabledReason, initial = "", submitLabel = "Submit for evaluation", draftKey }: {
  onSubmit: (answer: string) => void; pending: boolean; disabled?: boolean; disabledReason?: string; initial?: string; submitLabel?: string;
  /** Saves the text in this browser as the student types, so a refresh or failed request loses nothing. */
  draftKey?: string;
}) {
  const [answer, setAnswer] = useState(() => readDraft(draftKey) ?? initial);
  const [restored, setRestored] = useState(() => !!readDraft(draftKey));
  useEffect(() => {
    if (!draftKey) return;
    const timer = setTimeout(() => {
      try {
        if (answer.trim()) localStorage.setItem(DRAFT_PREFIX + draftKey, answer);
        else localStorage.removeItem(DRAFT_PREFIX + draftKey);
      } catch {
        /* storage unavailable: the draft just isn't kept */
      }
    }, 400);
    return () => clearTimeout(timer);
  }, [answer, draftKey]);
  const words = wordCount(answer);
  const tooLong = answer.length > MAX_ANSWER_CHARS;
  const tooShort = words < MIN_ANSWER_WORDS;
  const canSubmit = !disabled && !pending && !tooLong && !tooShort;

  return (
    <form onSubmit={(e) => { e.preventDefault(); if (canSubmit) onSubmit(answer); }} className="space-y-3">
      <div className="flex items-center justify-between gap-3">
        <label htmlFor="answer" className="label mb-0">Your answer</label>
        {restored && answer && (
          <span className="text-xs text-muted">
            Draft restored ·{" "}
            <button type="button" className="font-semibold text-brand" onClick={() => { setAnswer(""); setRestored(false); }}>Clear</button>
          </span>
        )}
      </div>
      <textarea id="answer" value={answer} onChange={(e) => setAnswer(e.target.value)} disabled={disabled || pending}
        placeholder="Explain in your own words. Cover the key ideas, use correct terms and give an example where it helps."
        className="input min-h-64 resize-y text-[1rem] leading-relaxed" aria-describedby="answer-help"
        onKeyDown={(e) => { if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && canSubmit) onSubmit(answer); }} />
      <div id="answer-help" className="flex flex-wrap items-center justify-between gap-3 text-xs">
        <span className={cx(tooLong ? "font-semibold text-bad" : "text-muted")}>
          {words} words · {answer.length.toLocaleString()} / {MAX_ANSWER_CHARS.toLocaleString()} characters
          {tooLong && " — too long, please shorten it"}
        </span>
        <span className="hidden text-muted sm:inline">{draftKey ? "Saved as you type · " : ""}Ctrl/⌘ + Enter to submit</span>
      </div>
      {disabled && disabledReason && <p className="text-sm text-warn">{disabledReason}</p>}
      <div className="flex justify-end">
        <Button type="submit" size="lg" loading={pending} disabled={!canSubmit} icon={<Send className="size-4" />}>
          {submitLabel}
        </Button>
      </div>
    </form>
  );
}
