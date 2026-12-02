import { ArrowLeft, Download, EyeOff, Flag, Pencil, Send, Trash2, Users } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Modal, useToast } from "../../components/ui/overlay";
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, LinkButton, PageHeader, PageSkeleton, Stat } from "../../components/ui/primitives";
import { api, download } from "../../lib/api";
import { cx, DIFFICULTY, formatDate, formatMarks, percentTone, toneSoft } from "../../lib/format";
import { useApi, useDocumentTitle } from "../../lib/hooks";
import type { Assignment, SubmissionGrid } from "../../lib/types";

export default function TeacherAssignmentDetail() {
  const { assignmentId } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const detail = useApi<Assignment>(`/api/assignments/${assignmentId}`);
  const grid = useApi<SubmissionGrid>(`/api/assignments/${assignmentId}/submissions`);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busy, setBusy] = useState(false);
  useDocumentTitle(detail.data?.title ?? "Assignment");

  if (detail.loading) return <PageSkeleton />;
  if (detail.error || !detail.data) return <ErrorState message={detail.error ?? "Not found"} onRetry={detail.reload} />;
  const a = detail.data;
  const rows = grid.data?.rows ?? [];
  const avg = rows.length ? rows.reduce((s, r) => s + r.percentage, 0) / rows.length : null;
  const flagged = rows.reduce((s, r) => s + r.needs_review, 0);

  async function setPublished(published: boolean) {
    setBusy(true);
    try {
      detail.setData(await api.patch<Assignment>(`/api/assignments/${assignmentId}`, { published }));
      toast(published ? "Published to students." : "Unpublished. Students can no longer see it.");
    } catch (err) {
      toast((err as Error).message, "bad");
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    try {
      await api.del(`/api/assignments/${assignmentId}`);
      toast("Assignment deleted.");
      navigate("/teach/assignments");
    } catch (err) {
      toast((err as Error).message, "bad");
      setConfirmDelete(false);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Link to="/teach/assignments" className="mb-4 inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink"><ArrowLeft className="size-4" /> Assignments</Link>
      <PageHeader title={a.title} subtitle={a.description ?? undefined}
        actions={<>
          <Button variant="secondary" disabled={!rows.length} icon={<Download className="size-4" />}
            onClick={() => download(`/api/assignments/${a.id}/gradebook.csv`, `${a.title.replace(/[^\w-]+/g, "_")}-gradebook.csv`).catch((err) => toast((err as Error).message, "bad"))}>CSV</Button>
          <LinkButton to={`/teach/assignments/${a.id}/edit`} variant="secondary" icon={<Pencil className="size-4" />}>Edit</LinkButton>
          {a.is_published
            ? <Button variant="secondary" onClick={() => setPublished(false)} loading={busy} icon={<EyeOff className="size-4" />}>Unpublish</Button>
            : <Button onClick={() => setPublished(true)} loading={busy} icon={<Send className="size-4" />}>Publish</Button>}
          <Button variant="ghost" onClick={() => setConfirmDelete(true)} aria-label="Delete assignment" icon={<Trash2 className="size-4" />} />
        </>} />

      <div className="mb-6 flex flex-wrap gap-2">
        {a.is_published ? <Badge tone="ok">Published {formatDate(a.published_at, false)}</Badge> : <Badge tone="warn">Draft — students can't see it</Badge>}
        <Badge tone={a.is_overdue ? "bad" : "neutral"}>{a.due_at ? `Due ${formatDate(a.due_at)}` : "No due date"}</Badge>
        <Badge tone="neutral">{a.allow_resubmission ? "Re-submission allowed" : "Single submission"}</Badge>
        <Badge tone="neutral">{a.reveal_model_answer ? "Model answer shown after grading" : "Model answer hidden"}</Badge>
      </div>

      <div className="grid grid-cols-3 gap-3 sm:gap-4">
        <Stat label="Students answered" value={rows.length} icon={<Users className="size-4" />} />
        <Stat label="Class average" value={avg === null ? "—" : `${Math.round(avg)}%`} tone="info" />
        <Stat label="Answers flagged" value={flagged} icon={<Flag className="size-4" />} tone={flagged ? "warn" : "ok"} />
      </div>

      <Card className="mt-6" padded={false}>
        <div className="p-5 sm:p-6 sm:pb-4"><CardHeader title="Submissions" subtitle="Latest answer per student and question. Click a mark to open and review it." /></div>
        {grid.loading ? <p className="px-6 pb-6 text-sm text-muted">Loading…</p> : grid.error ? <div className="px-6 pb-6"><ErrorState message={grid.error} /></div> : rows.length === 0 ? (
          <div className="px-6 pb-6"><EmptyState icon={<Users className="size-5" />} title="No answers yet">{a.is_published ? "Answers appear here as students submit them." : "Publish the assignment so students can answer."}</EmptyState></div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[40rem] text-sm">
              <thead className="border-y border-line bg-surface-2/50 text-xs text-muted">
                <tr>
                  <th className="sticky left-0 bg-surface-2 px-5 py-3 text-left font-semibold">Student</th>
                  {(grid.data?.questions ?? []).map((q, i) => (
                    <th key={q.id} className="px-3 py-3 text-center font-semibold" title={q.text}>Q{i + 1}<span className="block font-normal">/{q.max_marks}</span></th>
                  ))}
                  <th className="px-5 py-3 text-right font-semibold">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {rows.map((r) => (
                  <tr key={r.student.id}>
                    <td className="sticky left-0 bg-surface px-5 py-3">
                      <p className="font-medium text-ink">{r.student.name}</p>
                      {r.student.username && <p className="text-xs text-muted">@{r.student.username}</p>}
                    </td>
                    {r.cells.map((c, i) => (
                      <td key={i} className="px-2 py-2 text-center">
                        {c ? (
                          <Link to={`/teach/attempts/${c.id}`} className={cx("inline-flex min-w-14 items-center justify-center gap-1 rounded-lg px-2 py-1.5 font-mono text-xs font-semibold transition hover:ring-2 hover:ring-brand/40", toneSoft[percentTone(c.percentage)])}
                            title={c.needs_review && !c.reviewed ? "Flagged for review" : undefined}>
                            {formatMarks(c.marks)}{c.needs_review && !c.reviewed && <Flag className="size-3" />}
                          </Link>
                        ) : <span className="text-muted">—</span>}
                      </td>
                    ))}
                    <td className="px-5 py-3 text-right"><span className="font-mono font-semibold text-ink">{formatMarks(r.total)}</span><span className="text-muted"> / {r.max_total}</span>
                      <p className="text-xs text-muted">{Math.round(r.percentage)}%</p></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card className="mt-6">
        <CardHeader title="Questions" />
        <ol className="space-y-3">
          {(a.questions ?? []).map((q, i) => (
            <li key={q.id} className="flex gap-3">
              <span className="w-6 shrink-0 text-right font-mono text-sm text-muted">{i + 1}.</span>
              <div className="min-w-0">
                <Link to={`/teach/questions/${q.id}`} className="font-medium text-ink hover:text-brand">{q.text}</Link>
                <p className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-muted">{q.topic} <Badge tone={DIFFICULTY[q.difficulty].tone}>{DIFFICULTY[q.difficulty].label}</Badge> {q.max_marks} marks
                  · {q.key_points?.length ?? 0} key points</p>
              </div>
            </li>
          ))}
        </ol>
      </Card>

      <Modal open={confirmDelete} onClose={() => setConfirmDelete(false)} title="Delete this assignment?"
        footer={<>
          <Button variant="secondary" onClick={() => setConfirmDelete(false)}>Cancel</Button>
          <Button variant="danger" onClick={remove} loading={busy} icon={<Trash2 className="size-4" />}>Delete</Button>
        </>}>
        <p className="text-sm text-muted">This permanently deletes “{a.title}”. The questions stay in the bank. Assignments that students have already answered can't be deleted — unpublish them instead.</p>
      </Modal>
    </>
  );
}
