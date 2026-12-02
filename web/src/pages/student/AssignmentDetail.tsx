import { ArrowLeft, ArrowRight, CheckCircle2, CircleDashed } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { VerdictBadge } from "../../components/evaluation/EvaluationResult";
import { Alert, Badge, Card, ErrorState, PageHeader, PageSkeleton } from "../../components/ui/primitives";
import { DIFFICULTY, formatDate, formatMarks } from "../../lib/format";
import { useApi, useDocumentTitle } from "../../lib/hooks";
import type { Assignment } from "../../lib/types";

export default function StudentAssignmentDetail() {
  const { assignmentId } = useParams();
  const { data, error, loading, reload } = useApi<Assignment>(`/api/student/assignments/${assignmentId}`);
  useDocumentTitle(data?.title ?? "Assignment");
  if (loading) return <PageSkeleton />;
  if (error || !data) return <ErrorState message={error ?? "Not found"} onRetry={reload} />;
  const questions = data.questions ?? [];
  const earned = questions.reduce((s, q) => s + (q.my_attempt?.marks ?? 0), 0);

  return (
    <>
      <Link to="/app/assignments" className="mb-4 inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink"><ArrowLeft className="size-4" /> Assignments</Link>
      <PageHeader title={data.title} subtitle={data.description ?? undefined}
        actions={<Badge tone="brand" className="px-3 py-1 text-sm">{formatMarks(Math.round(earned * 100) / 100)} / {data.total_marks} marks</Badge>} />
      <div className="mb-5 flex flex-wrap gap-2 text-xs text-muted">
        <Badge tone="neutral">{data.question_count} questions</Badge>
        <Badge tone={data.is_overdue ? "bad" : "neutral"}>{data.due_at ? `${data.is_overdue ? "Closed" : "Due"} ${formatDate(data.due_at)}` : "No due date"}</Badge>
        <Badge tone="neutral">{data.allow_resubmission ? "Re-submission allowed" : "One submission per question"}</Badge>
      </div>
      {data.is_overdue && <Alert tone="warn" className="mb-5">This assignment is closed. You can still review your graded answers.</Alert>}

      <ol className="space-y-3">
        {questions.map((q, i) => {
          const a = q.my_attempt;
          const target = a ? `/app/attempts/${a.id}` : `/app/assignments/${data.id}/questions/${q.id}`;
          return (
            <li key={q.id}>
              <Card padded={false}>
                <Link to={target} className="group flex items-center gap-4 p-4 sm:p-5">
                  <span className="grid size-9 shrink-0 place-items-center rounded-full bg-surface-2 font-mono text-sm font-semibold text-muted">{i + 1}</span>
                  <div className="min-w-0 flex-1">
                    <p className="font-medium text-ink group-hover:text-brand">{q.text}</p>
                    <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-muted">
                      <span>{q.topic}</span>
                      <Badge tone={DIFFICULTY[q.difficulty].tone}>{DIFFICULTY[q.difficulty].label}</Badge>
                      <span>{q.max_marks} marks</span>
                      {a && <VerdictBadge verdict={a.verdict} />}
                    </div>
                  </div>
                  <div className="hidden text-right @xl:block">
                    {a ? (
                      <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-ok"><CheckCircle2 className="size-4" />{formatMarks(a.marks, a.max_marks)}</span>
                    ) : (
                      <span className="inline-flex items-center gap-1.5 text-sm text-muted"><CircleDashed className="size-4" />Not answered</span>
                    )}
                  </div>
                  <ArrowRight className="size-4 shrink-0 text-muted" />
                </Link>
                {a && data.allow_resubmission && !data.is_overdue && (
                  <div className="border-t border-line px-5 py-2.5 text-right">
                    <Link to={`/app/assignments/${data.id}/questions/${q.id}`} className="text-xs font-semibold text-brand">Submit a new answer</Link>
                  </div>
                )}
              </Card>
            </li>
          );
        })}
      </ol>
    </>
  );
}
