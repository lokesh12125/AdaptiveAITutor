import { ArrowRight, CalendarClock, CheckCircle2, ClipboardList, Target } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge, EmptyState, ErrorState, LinkButton, PageHeader, PageSkeleton } from "../../components/ui/primitives";
import { cx, formatDate, plural } from "../../lib/format";
import { useApi, useDocumentTitle } from "../../lib/hooks";
import type { Assignment } from "../../lib/types";

export function assignmentState(a: Assignment) {
  const done = (a.answered ?? 0) >= a.question_count;
  if (done) return { label: "Completed", tone: "ok" as const };
  if (a.is_overdue) return { label: "Closed", tone: "neutral" as const };
  if ((a.answered ?? 0) > 0) return { label: "In progress", tone: "info" as const };
  return { label: "Not started", tone: "warn" as const };
}

export default function StudentAssignments() {
  useDocumentTitle("Assignments");
  const { data, error, loading, reload } = useApi<{ assignments: Assignment[] }>("/api/student/assignments");
  if (loading) return <PageSkeleton />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  const items = data?.assignments ?? [];
  const open = items.filter((a) => assignmentState(a).label !== "Completed" && !a.is_overdue);

  return (
    <>
      <PageHeader icon={<ClipboardList />} title="Assignments"
        subtitle="Question sets from your teachers. Each answer is graded the moment you submit it." />
      {items.length === 0 ? (
        <EmptyState icon={<ClipboardList />} title="No assignments yet"
          action={<LinkButton to="/app/practice" icon={<Target className="size-4" />}>Go to practice</LinkButton>}>
          Your teacher hasn't published anything yet. Meanwhile, sharpen up with practice questions — they're graded the same way.
        </EmptyState>
      ) : (
        <>
          <p className="mb-4 text-sm font-medium text-muted">{plural(open.length, "open assignment")} · {plural(items.length, "assignment")} in total</p>
          <div className="grid grid-cols-1 gap-4 @2xl:grid-cols-2 @6xl:grid-cols-3">
            {items.map((a) => {
              const state = assignmentState(a);
              const answered = a.answered ?? 0;
              const pct = (answered / Math.max(1, a.question_count)) * 100;
              return (
                <Link key={a.id} to={`/app/assignments/${a.id}`} className="card card-interactive group flex flex-col p-5 sm:p-6">
                  <div className="flex items-start justify-between gap-3">
                    <span className={cx("grid size-11 shrink-0 place-items-center rounded-2xl", state.tone === "ok" ? "bg-ok-soft text-ok" : "bg-brand-soft text-brand")}>
                      {state.tone === "ok" ? <CheckCircle2 className="size-5" /> : <ClipboardList className="size-5" />}
                    </span>
                    <Badge tone={state.tone}>{state.label}</Badge>
                  </div>
                  <h2 className="mt-4 text-lg font-bold leading-snug text-ink group-hover:text-brand">{a.title}</h2>
                  {a.description && <p className="mt-1.5 line-clamp-2 text-sm text-muted">{a.description}</p>}
                  <div className="mt-auto pt-5">
                    <div className="flex items-center justify-between text-[0.875rem] font-medium text-muted">
                      <span>{answered} of {a.question_count} answered · {a.total_marks} marks</span>
                      <span className="font-semibold text-ink-2">{Math.round(pct)}%</span>
                    </div>
                    <div className="mt-2 h-2 overflow-hidden rounded-full bg-surface-3">
                      <div className={cx("h-full rounded-full transition-[width]", state.tone === "ok" ? "bg-ok-fill" : "bg-brand-gradient")} style={{ width: `${pct}%` }} />
                    </div>
                    <div className="mt-4 flex items-center justify-between border-t border-line pt-4 text-[0.875rem]">
                      <span className="inline-flex items-center gap-1.5 text-muted"><CalendarClock className="size-4" />{a.due_at ? `${a.is_overdue ? "Closed" : "Due"} ${formatDate(a.due_at)}` : "No due date"}</span>
                      <span className="inline-flex items-center gap-1 font-semibold text-brand">{state.tone === "ok" ? "Review" : "Open"} <ArrowRight className="size-4 transition group-hover:translate-x-0.5" /></span>
                    </div>
                  </div>
                </Link>
              );
            })}
          </div>
        </>
      )}
    </>
  );
}
