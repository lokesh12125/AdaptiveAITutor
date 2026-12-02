import { Copy, Target, TrendingDown } from "lucide-react";
import { useApi } from "../../lib/hooks";
import { Meter } from "../ui/charts";
import { Alert, Badge, Card, CardHeader, Stat } from "../ui/primitives";

interface Analytics {
  summary: {
    students?: number; average_percentage?: number; median_percentage?: number; highest_percentage?: number;
    lowest_percentage?: number; pass_mark_percent?: number; pass_rate?: number; answers_needing_review?: number;
  };
  question_averages: { number: number; label: string; max_marks: number; average: number }[];
  weakest_criteria: { question: string; criterion: string; average: number; students: number }[];
  missed_concepts: { concept: string; count: number; students: string[] }[];
}
interface CopyCheck {
  pairs_flagged: number;
  flags: { question: string; student_a: string; student_b: string; phrase_overlap: number; cosine: number; shared_phrases: string[] }[];
}

/** Class-level results for an exam: averages, weak spots, likely copying. */
export function ExamInsights({ examId, refreshKey }: { examId: string; refreshKey: number }) {
  const analytics = useApi<Analytics>(`/api/exams/${examId}/analytics?v=${refreshKey}`);
  const copies = useApi<CopyCheck>(`/api/exams/${examId}/copy-check?v=${refreshKey}`);
  const s = analytics.data?.summary;
  if (!s?.students) return null;

  return (
    <section className="mt-6 space-y-6" aria-label="Class insights">
      <h2 className="text-lg font-bold text-ink">Class insights</h2>
      <div className="grid grid-cols-2 gap-3 sm:gap-4 @5xl:grid-cols-4">
        <Stat label="Class average" value={`${Math.round(s.average_percentage ?? 0)}%`} hint={`Median ${Math.round(s.median_percentage ?? 0)}%`} />
        <Stat label="Pass rate" value={`${Math.round(s.pass_rate ?? 0)}%`} tone="ok" hint={`Pass mark ${s.pass_mark_percent}%`} />
        <Stat label="Range" value={<span className="text-2xl">{Math.round(s.lowest_percentage ?? 0)}–{Math.round(s.highest_percentage ?? 0)}%</span>} tone="info" />
        <Stat label="Answers to review" value={s.answers_needing_review ?? 0} tone={s.answers_needing_review ? "warn" : "ok"} />
      </div>

      <div className="grid grid-cols-1 gap-6 @4xl:grid-cols-2">
        <Card>
          <CardHeader title="By question" subtitle="Average score on each question" />
          <ul className="space-y-4">
            {analytics.data!.question_averages.map((q) => (
              <li key={q.number}>
                <div className="mb-1.5 flex justify-between text-sm"><span className="font-medium text-ink">{q.label}</span><span className="text-muted">{Math.round(q.average)}%</span></div>
                <Meter value={q.average} max={100} label={`${q.label} average`} />
              </li>
            ))}
          </ul>
        </Card>
        <Card>
          <CardHeader title="Weakest areas" subtitle="Rubric criteria with the lowest class average" />
          {analytics.data!.weakest_criteria.length ? (
            <ul className="space-y-3">
              {analytics.data!.weakest_criteria.slice(0, 6).map((c) => (
                <li key={`${c.question}-${c.criterion}`} className="flex items-center gap-3 text-sm">
                  <TrendingDown className="size-4 shrink-0 text-bad" />
                  <span className="min-w-0 flex-1"><span className="font-medium text-ink">{c.criterion}</span> <span className="text-muted">· {c.question}</span></span>
                  <span className="font-mono text-muted">{Math.round(c.average)}%</span>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-muted">No criterion scores yet.</p>}
          {!!analytics.data!.missed_concepts.length && (
            <>
              <p className="mb-2 mt-5 flex items-center gap-1.5 text-sm font-semibold text-ink"><Target className="size-4 text-brand" />Most-missed concepts</p>
              <div className="flex flex-wrap gap-2">
                {analytics.data!.missed_concepts.slice(0, 10).map((c) => (
                  <Badge key={c.concept} tone="warn" title={c.students.join(", ")}>{c.concept} · {c.count}</Badge>
                ))}
              </div>
            </>
          )}
        </Card>
      </div>

      <Card>
        <CardHeader title="Copy check" subtitle="Pairs of students sharing many phrases that are not in the model answer. A flag is a prompt to look, not proof." />
        {!copies.data ? <p className="text-sm text-muted">Checking…</p> : copies.data.flags.length === 0 ? (
          <Alert tone="ok">No suspiciously similar answers found.</Alert>
        ) : (
          <ul className="space-y-3">
            {copies.data.flags.map((f, i) => (
              <li key={i} className="rounded-xl border border-line p-4">
                <p className="flex flex-wrap items-center gap-2 text-sm"><Copy className="size-4 text-bad" />
                  <b className="text-ink">{f.student_a}</b> and <b className="text-ink">{f.student_b}</b> on {f.question}
                  <Badge tone="bad">{Math.round(f.phrase_overlap * 100)}% shared phrases</Badge></p>
                {!!f.shared_phrases?.length && (
                  <p className="mt-2 text-xs text-muted">Shared: {f.shared_phrases.slice(0, 6).map((p) => `“${p}”`).join(", ")}</p>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </section>
  );
}
