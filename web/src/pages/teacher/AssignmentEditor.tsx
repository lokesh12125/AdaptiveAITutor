import { ArrowDown, ArrowLeft, ArrowUp, Plus, Search, Send, Save, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Field, Input, Textarea, Toggle } from "../../components/ui/form";
import { useToast } from "../../components/ui/overlay";
import { Alert, Badge, Button, Card, CardHeader, ErrorState, LinkButton, PageHeader, PageSkeleton } from "../../components/ui/primitives";
import { api } from "../../lib/api";
import { DIFFICULTY } from "../../lib/format";
import { useApi, useDocumentTitle } from "../../lib/hooks";
import type { Assignment, Question } from "../../lib/types";

/** ISO (UTC) → value for <input type="datetime-local"> in local time. */
function toLocalInput(iso: string | null) {
  if (!iso) return "";
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export default function AssignmentEditor() {
  const { assignmentId } = useParams();
  const editing = !!assignmentId;
  useDocumentTitle(editing ? "Edit assignment" : "New assignment");
  const navigate = useNavigate();
  const toast = useToast();
  const existing = useApi<Assignment>(editing ? `/api/assignments/${assignmentId}` : null);
  const bank = useApi<{ questions: Question[] }>("/api/questions");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [due, setDue] = useState("");
  const [resubmit, setResubmit] = useState(false);
  const [reveal, setReveal] = useState(true);
  const [selected, setSelected] = useState<string[]>([]);
  const [search, setSearch] = useState("");
  const [pending, setPending] = useState<"save" | "publish" | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const a = existing.data;
    if (!a) return;
    setTitle(a.title);
    setDescription(a.description ?? "");
    setDue(toLocalInput(a.due_at));
    setResubmit(a.allow_resubmission);
    setReveal(a.reveal_model_answer);
    setSelected((a.questions ?? []).map((q) => q.id));
  }, [existing.data]);

  const byId = useMemo(() => Object.fromEntries((bank.data?.questions ?? []).map((q) => [q.id, q])), [bank.data]);
  const available = (bank.data?.questions ?? []).filter((q) => !selected.includes(q.id)
    && (!search || `${q.text} ${q.topic}`.toLowerCase().includes(search.toLowerCase())));
  const totalMarks = selected.reduce((s, id) => s + (byId[id]?.max_marks ?? 0), 0);

  const move = (i: number, delta: number) => setSelected((list) => {
    const next = [...list];
    const [item] = next.splice(i, 1);
    next.splice(i + delta, 0, item);
    return next;
  });

  async function save(publish: boolean) {
    setPending(publish ? "publish" : "save");
    setError(null);
    const due_at = due ? new Date(due).toISOString() : null;
    try {
      if (editing) {
        await api.patch(`/api/assignments/${assignmentId}`, {
          title: title.trim(), description: description.trim() || null, due_at, allow_resubmission: resubmit,
          reveal_model_answer: reveal, ...(publish ? { published: true } : {}),
        });
        toast(publish ? "Assignment published." : "Assignment saved.");
        navigate(`/teach/assignments/${assignmentId}`);
      } else {
        const created = await api.post<Assignment>("/api/assignments", {
          title: title.trim(), description: description.trim() || null, question_ids: selected, due_at,
          allow_resubmission: resubmit, reveal_model_answer: reveal, publish,
        });
        toast(publish ? "Assignment published to students." : "Draft saved.");
        navigate(`/teach/assignments/${created.id}`);
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setPending(null);
    }
  }

  if (existing.loading || bank.loading) return <PageSkeleton />;
  if (existing.error || bank.error) return <ErrorState message={(existing.error || bank.error)!} />;
  const invalid = !title.trim() || selected.length === 0;

  return (
    <>
      <Link to="/teach/assignments" className="mb-4 inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink"><ArrowLeft className="size-4" /> Assignments</Link>
      <PageHeader title={editing ? "Edit assignment" : "New assignment"} subtitle="Students see the questions only after you publish." />
      <div className="grid grid-cols-1 gap-6 @5xl:grid-cols-5">
        <div className="space-y-6 @5xl:col-span-3">
          <Card>
            <div className="space-y-4">
              <Field label="Title" htmlFor="a-title"><Input id="a-title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} placeholder="Week 3 · Operating Systems" /></Field>
              <Field label="Instructions" htmlFor="a-desc" optional><Textarea id="a-desc" value={description} onChange={(e) => setDescription(e.target.value)} maxLength={4000} /></Field>
              <Field label="Due date" htmlFor="a-due" optional hint="Answers are not accepted after this time (your local time zone).">
                <Input id="a-due" type="datetime-local" value={due} onChange={(e) => setDue(e.target.value)} />
              </Field>
            </div>
          </Card>

          <Card>
            <CardHeader title={`Questions (${selected.length})`} subtitle={`${totalMarks} marks in total`} />
            {editing && <Alert tone="info" className="mb-4">Questions can't be changed after the assignment is created, to keep grading fair. Create a new assignment instead.</Alert>}
            {selected.length === 0 ? <p className="text-sm text-muted">Add questions from the bank on the right.</p> : (
              <ol className="space-y-2">
                {selected.map((id, i) => {
                  const q = byId[id];
                  return (
                    <li key={id} className="flex items-center gap-3 rounded-xl border border-line p-3">
                      <span className="w-6 text-right font-mono text-sm text-muted">{i + 1}</span>
                      <div className="min-w-0 flex-1">
                        <p className="line-clamp-2 text-sm font-medium text-ink">{q?.text ?? "(question unavailable)"}</p>
                        {q && <p className="text-xs text-muted">{q.topic} · {q.max_marks} marks</p>}
                      </div>
                      {!editing && (
                        <div className="flex shrink-0">
                          <button type="button" disabled={i === 0} onClick={() => move(i, -1)} className="rounded p-1.5 text-muted hover:bg-surface-2 disabled:opacity-30" aria-label="Move up"><ArrowUp className="size-4" /></button>
                          <button type="button" disabled={i === selected.length - 1} onClick={() => move(i, 1)} className="rounded p-1.5 text-muted hover:bg-surface-2 disabled:opacity-30" aria-label="Move down"><ArrowDown className="size-4" /></button>
                          <button type="button" onClick={() => setSelected((l) => l.filter((x) => x !== id))} className="rounded p-1.5 text-muted hover:bg-bad-soft hover:text-bad" aria-label="Remove"><X className="size-4" /></button>
                        </div>
                      )}
                    </li>
                  );
                })}
              </ol>
            )}
          </Card>
        </div>

        <div className="space-y-6 @5xl:col-span-2">
          <Card>
            <CardHeader title="Settings" />
            <div className="space-y-4">
              <Toggle checked={resubmit} onChange={setResubmit} label="Allow re-submission" description="Students may answer again; the latest answer counts." />
              <Toggle checked={reveal} onChange={setReveal} label="Show model answer after grading" description="Off = students see feedback but not the reference answer." />
            </div>
          </Card>

          {!editing && (
            <Card>
              <CardHeader title="Question bank" action={<LinkButton to="/teach/questions/new" variant="ghost" size="sm" icon={<Plus className="size-4" />}>New</LinkButton>} />
              <div className="relative mb-3">
                <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted" />
                <Input placeholder="Filter by text or topic" value={search} onChange={(e) => setSearch(e.target.value)} className="pl-9" aria-label="Filter questions" />
              </div>
              <ul className="max-h-[26.25rem] space-y-2 overflow-y-auto pr-1">
                {available.map((q) => (
                  <li key={q.id}>
                    <button type="button" onClick={() => setSelected((l) => [...l, q.id])}
                      className="flex w-full items-start gap-3 rounded-xl border border-line p-3 text-left transition hover:border-brand/50 hover:bg-surface-2/50">
                      <Plus className="mt-0.5 size-4 shrink-0 text-brand" />
                      <span className="min-w-0">
                        <span className="line-clamp-2 text-sm text-ink">{q.text}</span>
                        <span className="mt-1 flex gap-1.5 text-xs text-muted">{q.topic} <Badge tone={DIFFICULTY[q.difficulty].tone}>{DIFFICULTY[q.difficulty].label}</Badge></span>
                      </span>
                    </button>
                  </li>
                ))}
                {available.length === 0 && <li className="text-sm text-muted">No more questions match.</li>}
              </ul>
            </Card>
          )}

          {error && <Alert tone="bad">{error}</Alert>}
          <div className="flex flex-col gap-2 @xl:flex-row lg:flex-col">
            <Button size="lg" className="flex-1" onClick={() => save(true)} loading={pending === "publish"} disabled={invalid || !!pending || (editing && existing.data?.is_published)}
              icon={<Send className="size-4" />}>{editing && existing.data?.is_published ? "Published" : "Publish to students"}</Button>
            <Button size="lg" variant="secondary" className="flex-1" onClick={() => save(false)} loading={pending === "save"} disabled={invalid || !!pending}
              icon={<Save className="size-4" />}>{editing ? "Save changes" : "Save as draft"}</Button>
          </div>
        </div>
      </div>
    </>
  );
}
