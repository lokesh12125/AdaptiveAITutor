import { FileStack, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Field, Input, Textarea } from "../../components/ui/form";
import { Modal, useToast } from "../../components/ui/overlay";
import { Alert, Button, Card, EmptyState, ErrorState, PageHeader, PageSkeleton } from "../../components/ui/primitives";
import { api } from "../../lib/api";
import { formatDate } from "../../lib/format";
import { useApi, useDocumentTitle } from "../../lib/hooks";
import type { ExamSummary } from "../../lib/types";

interface DraftQuestion { question: string; model_answer: string; max_marks: string }
const blank = (): DraftQuestion => ({ question: "", model_answer: "", max_marks: "10" });

/** Written exams graded from whole answer sheets (typed, scanned or photographed). */
export default function Exams() {
  useDocumentTitle("Exams");
  const navigate = useNavigate();
  const toast = useToast();
  const { data, error, loading, reload } = useApi<{ exams: ExamSummary[] }>("/api/exams");
  const [creating, setCreating] = useState(false);
  const [title, setTitle] = useState("");
  const [subject, setSubject] = useState("");
  const [questions, setQuestions] = useState<DraftQuestion[]>([blank()]);
  const [pending, setPending] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const update = (i: number, patch: Partial<DraftQuestion>) => setQuestions((qs) => qs.map((q, j) => (j === i ? { ...q, ...patch } : q)));
  const invalid = !title.trim() || questions.some((q) => q.question.trim().length < 3 || q.model_answer.trim().length < 3 || !(Number(q.max_marks) > 0));

  async function create() {
    setPending(true);
    setFormError(null);
    try {
      const exam = await api.post<ExamSummary>("/api/exams", {
        title: title.trim(), subject: subject.trim() || null,
        questions: questions.map((q, i) => ({ number: i + 1, question: q.question.trim(), model_answer: q.model_answer.trim(), max_marks: Number(q.max_marks) })),
      });
      toast("Exam created.");
      navigate(`/teach/exams/${exam.id}`);
    } catch (err) {
      setFormError((err as Error).message);
    } finally {
      setPending(false);
    }
  }

  if (loading) return <PageSkeleton />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  const exams = data?.exams ?? [];

  return (
    <>
      <PageHeader icon={<FileStack />} title="Exams & answer sheets" subtitle="Grade a whole class from typed, scanned or photographed answer sheets labelled Q1, Q2…"
        actions={<Button onClick={() => setCreating(true)} icon={<Plus className="size-4" />}>New exam</Button>} />
      {exams.length === 0 ? (
        <EmptyState icon={<FileStack className="size-5" />} title="No exams yet" action={<Button onClick={() => setCreating(true)}>Create an exam</Button>}>
          An exam is a numbered set of questions with answer keys. Upload a ZIP of answer sheets to grade everyone at once.
        </EmptyState>
      ) : (
        <div className="grid grid-cols-1 gap-4 @2xl:grid-cols-2">
          {exams.map((e) => (
            <Link key={e.id} to={`/teach/exams/${e.id}`} className="card group p-5 transition hover:border-brand/50">
              <h2 className="font-semibold text-ink group-hover:text-brand">{e.title}</h2>
              <p className="mt-1 text-sm text-muted">{e.subject ?? "No subject"} · created {formatDate(e.created_at, false)}</p>
              <p className="mt-4 text-xs text-muted">{e.question_count} questions · {e.total_marks} marks · {e.submission_count} answer sheets</p>
            </Link>
          ))}
        </div>
      )}

      <Modal open={creating} onClose={() => setCreating(false)} title="New exam" wide
        footer={<><Button variant="secondary" onClick={() => setCreating(false)}>Cancel</Button><Button onClick={create} loading={pending} disabled={invalid}>Create exam</Button></>}>
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-4 @lg:grid-cols-2">
            <Field label="Title" htmlFor="e-title"><Input id="e-title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} /></Field>
            <Field label="Subject" htmlFor="e-subject" optional><Input id="e-subject" value={subject} onChange={(e) => setSubject(e.target.value)} maxLength={100} /></Field>
          </div>
          {questions.map((q, i) => (
            <Card key={i} className="space-y-3 !p-4">
              <div className="flex items-center justify-between">
                <span className="font-mono text-sm font-semibold text-brand">Q{i + 1}</span>
                {questions.length > 1 && <button type="button" onClick={() => setQuestions((qs) => qs.filter((_, j) => j !== i))} className="rounded p-1.5 text-muted hover:text-bad" aria-label={`Remove Q${i + 1}`}><Trash2 className="size-4" /></button>}
              </div>
              <Field label="Question" htmlFor={`eq-${i}`}><Textarea id={`eq-${i}`} value={q.question} onChange={(e) => update(i, { question: e.target.value })} className="min-h-16" /></Field>
              <Field label="Model answer" htmlFor={`ea-${i}`}><Textarea id={`ea-${i}`} value={q.model_answer} onChange={(e) => update(i, { model_answer: e.target.value })} className="min-h-20" /></Field>
              <Field label="Marks" htmlFor={`em-${i}`}><Input id={`em-${i}`} type="number" min={1} value={q.max_marks} onChange={(e) => update(i, { max_marks: e.target.value })} className="w-28" /></Field>
            </Card>
          ))}
          <Button variant="ghost" onClick={() => setQuestions((qs) => [...qs, blank()])} icon={<Plus className="size-4" />}>Add question</Button>
          {formError && <Alert tone="bad">{formError}</Alert>}
        </div>
      </Modal>
    </>
  );
}
