import { BookOpenCheck, Flag } from "lucide-react";
import { useState } from "react";
import { EvaluationResult, IntegrityNotice, VerdictBadge } from "../../components/evaluation/EvaluationResult";
import { ReviewPanel } from "../../components/evaluation/ReviewPanel";
import { Modal } from "../../components/ui/overlay";
import { Badge, Card, EmptyState, ErrorState, PageHeader, PageSkeleton } from "../../components/ui/primitives";
import { cx, formatMarks, percentTone, timeAgo, toneText } from "../../lib/format";
import { useApi, useDocumentTitle } from "../../lib/hooks";
import type { Evaluation } from "../../lib/types";

export default function ReviewQueue() {
  useDocumentTitle("Review queue");
  const { data, error, loading, reload, setData } = useApi<{ pending: number; evaluations: Evaluation[] }>("/api/review/queue?limit=50");
  const [open, setOpen] = useState<Evaluation | null>(null);

  if (loading) return <PageSkeleton />;
  if (error || !data) return <ErrorState message={error ?? "No data"} onRetry={reload} />;

  return (
    <>
      <PageHeader icon={<BookOpenCheck />} title="Review queue" subtitle="Answers the AI was unsure about or flagged. Approve the score, or override it with a reason." />
      {data.evaluations.length === 0 ? (
        <EmptyState icon={<BookOpenCheck className="size-5" />} title="All caught up">Nothing is waiting for review.</EmptyState>
      ) : (
        <>
          <p className="mb-3 text-sm text-muted"><b className="text-ink">{data.pending}</b> waiting · oldest first</p>
          <ul className="space-y-3">
            {data.evaluations.map((e) => {
              const pct = e.final_score * 10;
              const reasons = e.integrity?.review_reasons ?? [];
              return (
                <li key={e.id}>
                  <button onClick={() => setOpen(e)} className="card flex w-full items-start gap-4 p-4 text-left transition hover:border-brand/50 sm:p-5">
                    <span className={cx("w-14 shrink-0 text-right font-mono text-lg font-bold", toneText[percentTone(pct)])}>{Math.round(pct)}%</span>
                    <span className="min-w-0 flex-1">
                      <span className="line-clamp-1 font-medium text-ink">{e.question}</span>
                      <span className="mt-1 line-clamp-2 block text-sm text-muted">{e.student_answer}</span>
                      <span className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted">
                        <VerdictBadge verdict={e.scores?.verdict} />
                        <span>{formatMarks(e.scores?.marks)} / {formatMarks(e.scores?.max_marks)} marks</span>
                        <span>· confidence {Math.round((e.confidence_score ?? 0) * 100)}%</span>
                        <span>· {timeAgo(e.created_at)}</span>
                        {reasons.slice(0, 2).map((r) => <Badge key={r} tone="warn" className="max-w-full !whitespace-normal text-left"><Flag className="size-3 shrink-0" />{r.length > 60 ? `${r.slice(0, 57)}…` : r}</Badge>)}
                      </span>
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </>
      )}

      <Modal open={!!open} onClose={() => setOpen(null)} title="Review answer" side>
        {open && (
          <div className="space-y-6">
            <Card>
              <p className="text-xs font-semibold uppercase tracking-wider text-muted">Question</p>
              <p className="mt-1 font-medium text-ink">{open.question}</p>
            </Card>
            <ReviewPanel evaluationId={open.id} aiScore={open.final_score} maxMarks={open.scores?.max_marks ?? 10} review={open.review}
              onDone={() => {
                setData({ ...data, pending: Math.max(0, data.pending - 1), evaluations: data.evaluations.filter((x) => x.id !== open.id) });
                setOpen(null);
              }} />
            {open.integrity && <IntegrityNotice flags={open.integrity.flags ?? []} />}
            <EvaluationResult scores={open.scores} feedback={open.feedback} answer={open.student_answer ?? ""} review={open.review} teacherView />
          </div>
        )}
      </Modal>
    </>
  );
}
