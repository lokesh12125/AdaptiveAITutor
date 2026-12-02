import {
  Calculator, CheckCircle2, ChevronDown, CircleDashed, Eye, EyeOff, Lightbulb, ShieldAlert, ThumbsDown, ThumbsUp,
  UserCheck, XCircle,
} from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";
import { cx, formatMarks, percentTone, toneSoft, toneText, VERDICTS } from "../../lib/format";
import type { CriterionScore, Feedback, KeyPoint, Review, Scores } from "../../lib/types";
import { Meter, ScoreRing } from "../ui/charts";
import { Alert, Badge, Card, CardHeader } from "../ui/primitives";

interface Props {
  scores: Scores;
  feedback: Feedback;
  answer: string;
  review?: Review | null;
  needsReview?: boolean;
  reviewReasons?: string[];
  /** Teacher view shows grader internals (method, confidence, sample scores). */
  teacherView?: boolean;
}

export function EvaluationResult({ scores, feedback, answer, review, needsReview, reviewReasons, teacherView }: Props) {
  const breakdown = scores.breakdown;
  const maxMarks = breakdown?.max_marks ?? scores.max_marks ?? 10;
  const overridden = review?.teacher_score !== null && review?.teacher_score !== undefined;
  const finalScore = overridden ? review!.teacher_score! : scores.final_score;
  const percent = finalScore * 10;
  const marks = (finalScore / 10) * maxMarks;
  const verdict = VERDICTS[scores.verdict] ?? VERDICTS.partially_correct;
  const offline = scores.evaluation_method === "rule-based";
  const reviewed = review?.status === "approved" || review?.status === "overridden";
  const points = scores.key_points ?? [];
  const keyPointsLabel = points.length ? `${points.filter((k) => k.status === "covered").length}/${points.length}` : "—";
  const evidenceByKey = useMemo(() => {
    const map: Record<string, CriterionScore> = {};
    for (const c of scores.criteria_scores ?? []) map[(c.key ?? c.criterion).toLowerCase()] = c;
    return map;
  }, [scores.criteria_scores]);

  return (
    <div className="space-y-6">
      {/* Headline */}
      <Card className="relative overflow-hidden" padded={false}>
        <div aria-hidden className="aurora pointer-events-none absolute inset-0 opacity-80" />
        <div className="relative flex flex-col gap-6 p-6 sm:p-8 @2xl:flex-row @2xl:items-center">
          <div className="mx-auto shrink-0 @2xl:mx-0">
            <ScoreRing percent={percent} size={164} label={`${Math.round(percent)}%`} sublabel={`${formatMarks(Math.round(marks * 100) / 100)} / ${formatMarks(maxMarks)} marks`} />
          </div>
          <div className="min-w-0 flex-1 text-center @2xl:text-left">
            <div className="flex flex-wrap items-center justify-center gap-2 @2xl:justify-start">
              <Badge tone={verdict.tone} className="px-3 py-1 text-sm" title={verdict.hint}>{scores.verdict_label || verdict.label}</Badge>
              <Badge tone="neutral">Grade {scores.grade}</Badge>
              {overridden && <Badge tone="brand"><UserCheck className="size-3.5" /> Teacher-adjusted</Badge>}
              {review?.status === "approved" && <Badge tone="ok"><UserCheck className="size-3.5" /> Teacher-approved</Badge>}
              {offline && <Badge tone="warn">Offline estimate</Badge>}
            </div>
            <p className="mt-3 text-xl font-bold leading-snug text-ink sm:text-2xl">{feedback.headline || verdict.hint}</p>
            {feedback.summary && <p className="mx-auto mt-2 max-w-3xl leading-relaxed text-muted @2xl:mx-0">{feedback.summary}</p>}
            {teacherView && (
              <p className="mt-3 text-xs text-muted">
                Method: <span className="font-semibold text-ink-2">{scores.evaluation_method}</span>
                {scores.model && <> · Model: <span className="font-semibold text-ink-2">{scores.model}</span></>}
                {" · "}Confidence: <span className="font-semibold text-ink-2">{Math.round((scores.confidence_score ?? 0) * 100)}%</span>
              </p>
            )}
          </div>
          <dl className="grid grid-cols-3 gap-3 @2xl:w-48 @2xl:grid-cols-1 @5xl:w-56">
            {[
              ["Marks", `${formatMarks(Math.round(marks * 100) / 100)}/${formatMarks(maxMarks)}`],
              ["Points", keyPointsLabel],
              ["Confidence", `${Math.round((scores.confidence_score ?? 0) * 100)}%`],
            ].map(([label, value]) => (
              <div key={label} className="min-w-0 rounded-2xl border border-line bg-surface/80 px-2 py-2.5 text-center backdrop-blur @2xl:px-3 @2xl:text-left">
                <dt className="truncate text-[0.75rem] font-bold uppercase tracking-wide text-muted sm:text-[0.75rem]">{label}</dt>
                <dd className="mt-0.5 truncate font-mono text-[0.875rem] font-semibold text-ink sm:text-[1rem]">{value}</dd>
              </div>
            ))}
          </dl>
        </div>
      </Card>

      {overridden && (
        <Alert tone="brand" title="Your teacher reviewed this answer">
          The AI scored it {formatMarks(Math.round(scores.final_score / 10 * maxMarks * 100) / 100)} / {formatMarks(maxMarks)};
          the teacher set it to {formatMarks(Math.round(marks * 100) / 100)} / {formatMarks(maxMarks)}.
          {review?.teacher_feedback && <p className="mt-1.5 italic">“{review.teacher_feedback}”</p>}
        </Alert>
      )}
      {review?.status === "approved" && review.teacher_feedback && (
        <Alert tone="ok" title="Teacher comment">{review.teacher_feedback}</Alert>
      )}
      {offline && !reviewed && (
        <Alert tone="warn" title="Offline estimate — not graded by AI">
          No AI grader was available, so this score comes from keyword matching against the answer key. It can miss
          correct ideas written in other words. Treat it as provisional until a teacher reviews it.
        </Alert>
      )}
      {needsReview && !reviewed && !offline && (
        <Alert tone="warn" title="Flagged for teacher review">
          The score is provisional until a teacher checks it.
          {reviewReasons && reviewReasons.length > 0 && (
            <ul className="mt-1 list-disc pl-5">{reviewReasons.map((r) => <li key={r}>{r}</li>)}</ul>
          )}
        </Alert>
      )}

      <div className="grid grid-cols-1 gap-6 @5xl:grid-cols-5">
        {/* Criteria */}
        <Card className="@5xl:col-span-3">
          <CardHeader title="Rubric breakdown" icon={<Calculator className="size-[1.125rem]" />} subtitle="Seven criteria, each scored 0–10 and weighted. Tap a row for the reason." />
          <ul className="divide-y divide-line">
            {(breakdown?.criteria ?? []).map((row) => (
              <CriterionRow key={row.key} label={row.label} weight={row.weight} score={row.score}
                contribution={row.contribution} detail={evidenceByKey[row.key] ?? evidenceByKey[row.label.toLowerCase()]}
                teacherView={teacherView} />
            ))}
          </ul>
          {breakdown && <ScoreMath breakdown={breakdown} />}
        </Card>

        {/* Key points */}
        <Card className="@5xl:col-span-2">
          <CardHeader title="Key points" icon={<CheckCircle2 className="size-[1.125rem]" />} subtitle="What a complete answer should contain." />
          <KeyPointList points={scores.key_points ?? []} />
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-6 @3xl:grid-cols-3">
        <ListCard title="Strengths" icon={<ThumbsUp className="size-4" />} tone="ok" items={feedback.strengths}
          empty="No clear strengths were identified." />
        <ListCard title="Weaknesses" icon={<ThumbsDown className="size-4" />} tone="bad" items={feedback.weaknesses}
          empty="No major weaknesses." />
        <ListCard title="How to improve" icon={<Lightbulb className="size-4" />} tone="brand" items={feedback.improvement_tips}
          empty="Nothing to add — well done." />
      </div>

      <AnswerWithEvidence answer={answer} criteria={scores.criteria_scores ?? []} />

      {feedback.model_answer && <ModelAnswer text={feedback.model_answer} />}
    </div>
  );
}

function CriterionRow({ label, weight, score, contribution, detail, teacherView }: {
  label: string; weight: number; score: number; contribution: number; detail?: CriterionScore; teacherView?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const tone = percentTone(score * 10);
  return (
    <li className="py-3 first:pt-0">
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open}
        className="flex w-full items-center gap-3 text-left">
        <div className="min-w-0 flex-1">
          <div className="flex items-baseline justify-between gap-3">
            <span className="text-sm font-medium text-ink">
              {label} <span className="ml-1 text-xs font-normal text-muted">{Math.round(weight)}%</span>
            </span>
            <span className={cx("font-mono text-sm font-semibold", toneText[tone])}>{score.toFixed(1)}<span className="text-muted">/10</span></span>
          </div>
          <Meter value={score} className="mt-2" label={`${label} score`} />
        </div>
        <ChevronDown className={cx("size-4 shrink-0 text-muted transition", open && "rotate-180")} aria-hidden />
      </button>
      {open && (
        <div className="mt-3 space-y-2 rounded-xl bg-surface-2 p-3 text-sm animate-fade-up">
          <p className="text-ink/90">{detail?.reason || "No reason was recorded for this criterion."}</p>
          {detail?.evidence && (
            <blockquote className="border-l-2 border-brand pl-3 text-muted italic">“{detail.evidence}”
              {detail.evidence_status === "not_found" && <span className="ml-2 not-italic text-warn">(quote not found in the answer — not credited)</span>}
            </blockquote>
          )}
          <p className="text-xs text-muted">
            Adds {contribution.toFixed(2)} to the total ({Math.round(weight)}% × {score.toFixed(1)}).
            {teacherView && detail?.sample_scores && detail.sample_scores.length > 1 && <> Independent gradings: {detail.sample_scores.join(", ")}.</>}
          </p>
        </div>
      )}
    </li>
  );
}

function ScoreMath({ breakdown }: { breakdown: NonNullable<Scores["breakdown"]> }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="mt-4 rounded-xl border border-line">
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open}
        className="flex w-full items-center gap-2 px-4 py-3 text-sm font-semibold text-ink">
        <Calculator className="size-4 text-brand" /> How the score was calculated
        <ChevronDown className={cx("ml-auto size-4 text-muted transition", open && "rotate-180")} />
      </button>
      {open && (
        <div className="space-y-2 border-t border-line px-4 py-3 text-sm text-muted">
          <p className="font-mono text-xs text-ink">{breakdown.formula}</p>
          <ol className="list-decimal space-y-1 pl-5">
            <li>Weighted total of the seven criteria: <b className="text-ink">{breakdown.raw_total.toFixed(2)} / 10</b></li>
            {breakdown.cap.applied ? (
              <li>Verdict cap applied: <b className="text-ink">{breakdown.verdict_label}</b> answers are capped at {breakdown.cap.limit} / 10. {breakdown.cap.reason}</li>
            ) : (
              <li>No verdict cap applied.</li>
            )}
            {breakdown.adjusted_by && <li>Adjusted by {breakdown.adjusted_by}.</li>}
            <li>Final: <b className="text-ink">{breakdown.total.toFixed(2)} / 10</b> → {breakdown.total.toFixed(2)} ÷ 10 × {breakdown.max_marks} = <b className="text-ink">{formatMarks(breakdown.marks)} marks</b></li>
          </ol>
          <p className="text-xs">Verdict: {breakdown.verdict_reason}</p>
        </div>
      )}
    </div>
  );
}

const pointMeta = {
  covered: { icon: CheckCircle2, tone: "ok", label: "Covered" },
  partial: { icon: CircleDashed, tone: "warn", label: "Partly covered" },
  missing: { icon: XCircle, tone: "bad", label: "Missing" },
} as const;

function KeyPointList({ points }: { points: KeyPoint[] }) {
  if (!points.length) return <p className="text-sm text-muted">No key points were assessed for this answer.</p>;
  const covered = points.filter((p) => p.status === "covered").length;
  return (
    <div>
      <p className="mb-3 text-sm text-muted"><b className="text-ink">{covered}</b> of {points.length} fully covered</p>
      <ul className="space-y-3">
        {points.map((p, i) => {
          const meta = pointMeta[p.status] ?? pointMeta.missing;
          const Icon = meta.icon;
          return (
            <li key={i} className="flex gap-3">
              <Icon className={cx("mt-0.5 size-[1.125rem] shrink-0", toneText[meta.tone])} aria-label={meta.label} />
              <div className="min-w-0 text-sm">
                <p className="text-ink">{p.point}</p>
                {p.evidence && p.status !== "missing" && <p className="mt-0.5 truncate text-xs italic text-muted">“{p.evidence}”</p>}
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function ListCard({ title, icon, tone, items, empty }: { title: string; icon: ReactNode; tone: "ok" | "bad" | "brand"; items?: string[]; empty: string }) {
  return (
    <Card>
      <div className="mb-3 flex items-center gap-2">
        <span className={cx("grid size-8 place-items-center rounded-lg", toneSoft[tone])}>{icon}</span>
        <h3 className="font-semibold text-ink">{title}</h3>
      </div>
      {items && items.length ? (
        <ul className="space-y-2 text-sm text-ink/90">
          {items.map((item, i) => (
            <li key={i} className="flex gap-2"><span className={cx("mt-2 size-1.5 shrink-0 rounded-full", tone === "ok" ? "bg-ok" : tone === "bad" ? "bg-bad" : "bg-brand")} />{item}</li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted">{empty}</p>
      )}
    </Card>
  );
}

/** The student's answer with the passages the grader quoted as evidence highlighted. */
function AnswerWithEvidence({ answer, criteria }: { answer: string; criteria: CriterionScore[] }) {
  const segments = useMemo(() => {
    const spans = criteria.flatMap((c) => (c.evidence_spans ?? []).map(([s, e]) => [s, e] as [number, number]))
      .filter(([s, e]) => e > s && s >= 0 && e <= answer.length)
      .sort((a, b) => a[0] - b[0]);
    const merged: [number, number][] = [];
    for (const span of spans) {
      const last = merged[merged.length - 1];
      if (last && span[0] <= last[1]) last[1] = Math.max(last[1], span[1]);
      else merged.push([...span]);
    }
    const out: { text: string; mark: boolean }[] = [];
    let cursor = 0;
    for (const [s, e] of merged) {
      if (s > cursor) out.push({ text: answer.slice(cursor, s), mark: false });
      out.push({ text: answer.slice(s, e), mark: true });
      cursor = e;
    }
    if (cursor < answer.length) out.push({ text: answer.slice(cursor), mark: false });
    return { out, count: merged.length };
  }, [answer, criteria]);

  return (
    <Card>
      <CardHeader title="Your answer" subtitle={segments.count ? "Highlighted passages are the evidence the grader quoted." : undefined} />
      <p className="whitespace-pre-wrap text-[1rem] leading-relaxed text-ink/90">
        {segments.out.map((s, i) => s.mark
          ? <mark key={i} className="rounded bg-brand-soft px-0.5 text-ink">{s.text}</mark>
          : <span key={i}>{s.text}</span>)}
      </p>
    </Card>
  );
}

function ModelAnswer({ text }: { text: string }) {
  const [show, setShow] = useState(false);
  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-semibold text-ink">Model answer</h2>
          <p className="text-sm text-muted">Compare after you have read the feedback.</p>
        </div>
        <button onClick={() => setShow((s) => !s)} className="inline-flex items-center gap-2 rounded-xl border border-line px-3 py-2 text-sm font-medium text-ink hover:bg-surface-2">
          {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />} {show ? "Hide" : "Reveal"}
        </button>
      </div>
      {show && <p className="mt-4 whitespace-pre-wrap rounded-xl bg-surface-2 p-4 text-[1rem] leading-relaxed text-ink/90 animate-fade-up">{text}</p>}
    </Card>
  );
}

export function VerdictBadge({ verdict }: { verdict: string | null | undefined }) {
  if (!verdict) return <Badge tone="neutral">Not graded</Badge>;
  const meta = VERDICTS[verdict as keyof typeof VERDICTS];
  return <Badge tone={meta?.tone ?? "neutral"} title={meta?.hint}>{meta?.label ?? verdict}</Badge>;
}

export function IntegrityNotice({ flags }: { flags: { type: string; detail: string }[] }) {
  if (!flags.length) return null;
  return (
    <Alert tone="warn" title="Integrity flags">
      <ul className="mt-1 space-y-1">
        {flags.map((f, i) => <li key={i} className="flex gap-2"><ShieldAlert className="mt-0.5 size-3.5 shrink-0" />{f.detail || f.type}</li>)}
      </ul>
    </Alert>
  );
}
