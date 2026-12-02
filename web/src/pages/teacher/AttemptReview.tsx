import { ArrowLeft, Copy, Download } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { EvaluationResult, IntegrityNotice } from "../../components/evaluation/EvaluationResult";
import { ReviewPanel } from "../../components/evaluation/ReviewPanel";
import { useToast } from "../../components/ui/overlay";
import { Alert, Badge, Button, Card, CardHeader, ErrorState, PageSkeleton } from "../../components/ui/primitives";
import { download } from "../../lib/api";
import { DIFFICULTY, formatDate } from "../../lib/format";
import { useApi, useDocumentTitle } from "../../lib/hooks";
import type { AttemptDetail, Evaluation } from "../../lib/types";

export default function AttemptReview() {
  const { attemptId } = useParams();
  const toast = useToast();
  const { data, error, loading, reload, setData } = useApi<AttemptDetail>(`/api/attempts/${attemptId}`);
  const [downloading, setDownloading] = useState(false);
  useDocumentTitle("Review answer");
  if (loading) return <PageSkeleton />;
  if (error || !data) return <ErrorState message={error ?? "Not found"} onRetry={reload} />;
  const e = data.evaluation;
  const q = data.question;
  const copiedFrom = data.flags?.copied_from_attempt;

  return (
    <div className="space-y-6">
      <Link to={data.assignment ? `/teach/assignments/${data.assignment.id}` : "/teach"} className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink">
        <ArrowLeft className="size-4" /> {data.assignment ? data.assignment.title : "Overview"}
      </Link>
      <Card>
        <div className="flex flex-col gap-3 @xl:flex-row @xl:items-start @xl:justify-between">
          <div className="min-w-0">
            <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
              <Badge tone="brand">{q.topic}</Badge>
              <Badge tone={DIFFICULTY[q.difficulty].tone}>{DIFFICULTY[q.difficulty].label}</Badge>
              <span className="text-muted">{data.student?.name ?? "Unknown student"} · attempt {data.attempt_number} · {formatDate(data.created_at)}</span>
            </div>
            <h1 className="text-lg font-semibold text-ink sm:text-xl">{q.text}</h1>
          </div>
          <Button variant="secondary" size="sm" loading={downloading} icon={<Download className="size-4" />} onClick={async () => {
            setDownloading(true);
            try { await download(`/api/evaluations/${e.id}/report.pdf`, `evaluation-${e.id.slice(0, 8)}.pdf`); }
            catch (err) { toast((err as Error).message, "bad"); }
            finally { setDownloading(false); }
          }}>PDF report</Button>
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-6 @6xl:grid-cols-3">
        <div className="space-y-6 @6xl:col-span-2">
          {copiedFrom && (
            <Alert tone="bad" title="Possible copying">
              This answer closely matches another student's answer. <Link to={`/teach/attempts/${copiedFrom}`} className="inline-flex items-center gap-1 font-semibold underline"><Copy className="size-3.5" />Open the other answer</Link>
            </Alert>
          )}
          {e.integrity && <IntegrityNotice flags={e.integrity.flags ?? []} />}
          <EvaluationResult scores={e.scores} feedback={e.feedback} answer={data.answer} review={e.review}
            needsReview={e.needs_review} reviewReasons={e.integrity?.review_reasons} teacherView />
        </div>
        <div className="space-y-6 @6xl:sticky @6xl:top-24 @6xl:self-start">
          <ReviewPanel evaluationId={e.id} aiScore={e.scores.final_score} maxMarks={e.scores.max_marks ?? q.max_marks} review={e.review}
            onDone={(review) => setData({ ...data, evaluation: { ...e, review, needs_review: false } as Evaluation, reviewed: review.teacher_score !== null })} />
          <Card>
            <CardHeader title="Answer key used" />
            {q.reference_answer ? <p className="line-clamp-[12] whitespace-pre-wrap text-sm text-muted">{q.reference_answer}</p>
              : <p className="text-sm text-warn">No reference answer — the AI used its own.</p>}
            {!!q.key_points?.length && (
              <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-ink/90">{q.key_points.map((p) => <li key={p}>{p}</li>)}</ul>
            )}
          </Card>
          {!!e.pipeline_trace?.length && (
            <Card>
              <CardHeader title="Pipeline trace" subtitle="Each agent's status and time" />
              <ul className="space-y-1.5 text-xs">
                {e.pipeline_trace.map((t, i) => (
                  <li key={i} className="flex justify-between gap-2"><span className="text-ink">{t.agent_icon} {t.agent_name}</span>
                    <span className={t.status === "completed" ? "text-muted" : "text-warn"}>{t.status} · {Math.round(t.duration_ms)} ms</span></li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
