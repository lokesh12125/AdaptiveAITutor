import { ArrowRight, CalendarClock, ClipboardList, Plus, Users } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge, EmptyState, ErrorState, LinkButton, PageHeader, PageSkeleton } from "../../components/ui/primitives";
import { formatDate, plural } from "../../lib/format";
import { useApi, useDocumentTitle } from "../../lib/hooks";
import type { Assignment } from "../../lib/types";

export default function TeacherAssignments() {
  useDocumentTitle("Assignments");
  const { data, error, loading, reload } = useApi<{ assignments: Assignment[] }>("/api/assignments");
  if (loading) return <PageSkeleton />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  const items = data?.assignments ?? [];
  return (
    <>
      <PageHeader icon={<ClipboardList />} title="Assignments" subtitle="Bundle questions, set a due date and publish to students. Answers are graded as they arrive."
        actions={<LinkButton to="/teach/assignments/new" icon={<Plus className="size-4" />}>New assignment</LinkButton>} />
      {items.length === 0 ? (
        <EmptyState icon={<ClipboardList />} title="No assignments yet" action={<LinkButton to="/teach/assignments/new" icon={<Plus className="size-4" />}>Create one</LinkButton>}>
          Pick questions from the bank, choose the rules, then publish when you're ready.
        </EmptyState>
      ) : (
        <div className="grid grid-cols-1 gap-4 @2xl:grid-cols-2 @6xl:grid-cols-3">
          {items.map((a) => (
            <Link key={a.id} to={`/teach/assignments/${a.id}`} className="card card-interactive group flex flex-col p-5 sm:p-6">
              <div className="flex items-start justify-between gap-3">
                <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-brand-soft text-brand"><ClipboardList className="size-5" /></span>
                {a.is_published ? <Badge tone={a.is_overdue ? "neutral" : "ok"}>{a.is_overdue ? "Closed" : "Published"}</Badge> : <Badge tone="warn">Draft</Badge>}
              </div>
              <h2 className="mt-4 text-lg font-bold leading-snug text-ink group-hover:text-brand">{a.title}</h2>
              {a.description && <p className="mt-1.5 line-clamp-2 text-sm text-muted">{a.description}</p>}
              <dl className="mt-auto grid grid-cols-3 gap-2 pt-5 text-center">
                {([["Questions", a.question_count], ["Marks", a.total_marks], ["Students", a.submissions ?? 0]] as const).map(([label, value]) => (
                  <div key={label} className="flex flex-col-reverse rounded-xl bg-surface-2 px-2 py-2.5">
                    <dt className="text-[0.75rem] font-semibold uppercase tracking-wider text-muted">{label}</dt>
                    <dd className="font-mono text-lg font-bold text-ink">{value}</dd>
                  </div>
                ))}
              </dl>
              <div className="mt-4 flex items-center justify-between border-t border-line pt-4 text-[0.875rem]">
                <span className="inline-flex items-center gap-1.5 text-muted"><CalendarClock className="size-4" />{a.due_at ? formatDate(a.due_at) : "No due date"}</span>
                <span className="inline-flex items-center gap-1 font-semibold text-brand"><Users className="size-4" />{plural(a.submissions ?? 0, "student")} <ArrowRight className="size-4 transition group-hover:translate-x-0.5" /></span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </>
  );
}
