import { Archive, ArrowLeft, Save, Sparkles } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AttemptList } from "../../components/evaluation/AttemptList";
import { KeyPointsEditor, WeightsEditor } from "../../components/evaluation/RubricFields";
import { Field, Input, Segmented, Textarea, Toggle } from "../../components/ui/form";
import { useToast } from "../../components/ui/overlay";
import { Alert, Button, Card, CardHeader, ErrorState, PageHeader, PageSkeleton } from "../../components/ui/primitives";
import { api } from "../../lib/api";
import { useApi, useDocumentTitle } from "../../lib/hooks";
import type { AttemptListItem, Difficulty, Question } from "../../lib/types";

const empty = {
  text: "", topic: "", difficulty: "medium" as Difficulty, max_marks: "10", reference_answer: "", reference_is_ai: false,
  key_points: [] as string[], notes: "", is_practice: false, custom_weights: false, weights: {} as Record<string, number>,
};

export default function QuestionEditor() {
  const { questionId } = useParams();
  const editing = !!questionId;
  useDocumentTitle(editing ? "Edit question" : "New question");
  const navigate = useNavigate();
  const toast = useToast();
  const existing = useApi<Question>(editing ? `/api/questions/${questionId}` : null);
  const topics = useApi<{ topics: string[] }>("/api/topics");
  const answers = useApi<{ attempts: AttemptListItem[] }>(editing ? `/api/attempts?question_id=${questionId}&limit=20` : null);
  const [form, setForm] = useState(empty);
  const [saving, setSaving] = useState(false);
  const [drafting, setDrafting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [draftError, setDraftError] = useState<string | null>(null);

  useEffect(() => {
    const q = existing.data;
    if (!q) return;
    setForm({
      text: q.text, topic: q.topic, difficulty: q.difficulty, max_marks: String(q.max_marks),
      reference_answer: q.reference_answer ?? "", reference_is_ai: !!q.reference_is_ai, key_points: q.key_points ?? [],
      notes: q.notes ?? "", is_practice: q.is_practice, custom_weights: !!q.custom_weights, weights: q.weights ?? {},
    });
  }, [existing.data]);

  const set = <K extends keyof typeof form>(key: K, value: (typeof form)[K]) => setForm((f) => ({ ...f, [key]: value }));

  async function draft() {
    setDrafting(true);
    setDraftError(null);
    try {
      const result = await api.post<{ model_answer: string; key_points: string[] }>("/api/questions/draft-reference",
        { text: form.text, topic: form.topic || undefined, difficulty: form.difficulty });
      setForm((f) => ({ ...f, reference_answer: result.model_answer, key_points: result.key_points, reference_is_ai: true }));
      toast("Draft ready — check it before saving.", "info");
    } catch (err) {
      setDraftError((err as Error).message);
    } finally {
      setDrafting(false);
    }
  }

  async function save(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    const body = {
      text: form.text.trim(), topic: form.topic.trim(), difficulty: form.difficulty, max_marks: Number(form.max_marks),
      reference_answer: form.reference_answer.trim() || null, reference_is_ai: form.reference_is_ai,
      key_points: form.key_points.map((p) => p.trim()).filter(Boolean), notes: form.notes.trim() || null,
      is_practice: form.is_practice, weights: form.custom_weights ? form.weights : null,
    };
    try {
      const saved = editing
        ? await api.patch<Question>(`/api/questions/${questionId}`, body)
        : await api.post<Question>("/api/questions", body);
      toast(editing ? "Question saved." : "Question created.");
      if (!editing) navigate(`/teach/questions/${saved.id}`, { replace: true });
      else existing.setData(saved);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  }

  async function toggleArchive() {
    const archived = !!existing.data?.is_archived;
    try {
      const saved = await api.patch<Question>(`/api/questions/${questionId}`, { is_archived: !archived });
      existing.setData(saved);
      toast(archived ? "Question restored." : "Question archived. Past answers are kept.");
    } catch (err) {
      toast((err as Error).message, "bad");
    }
  }

  if (existing.loading) return <PageSkeleton />;
  if (existing.error) return <ErrorState message={existing.error} onRetry={existing.reload} />;
  const marks = Number(form.max_marks);
  const invalid = form.text.trim().length < 10 || !form.topic.trim() || !(marks > 0 && marks <= 1000);

  return (
    <>
      <Link to="/teach/questions" className="mb-4 inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink"><ArrowLeft className="size-4" /> Question bank</Link>
      <PageHeader title={editing ? "Edit question" : "New question"}
        subtitle="The reference answer and key points are what the grader checks against. Students never see them before answering."
        actions={editing && existing.data ? (
          <Button variant="secondary" onClick={toggleArchive} icon={<Archive className="size-4" />}>{existing.data.is_archived ? "Restore" : "Archive"}</Button>
        ) : undefined} />

      <form onSubmit={save} className="grid grid-cols-1 gap-6 @5xl:grid-cols-3">
        <div className="space-y-6 @5xl:col-span-2">
          <Card>
            <div className="space-y-4">
              <Field label="Question" htmlFor="q-text" hint="At least 10 characters.">
                <Textarea id="q-text" value={form.text} onChange={(e) => set("text", e.target.value)} maxLength={4000}
                  placeholder="e.g. What is a deadlock? Explain the four necessary conditions." />
              </Field>
              <div className="grid grid-cols-1 gap-4 @lg:grid-cols-2">
                <Field label="Topic" htmlFor="q-topic">
                  <Input id="q-topic" list="topic-list" value={form.topic} onChange={(e) => set("topic", e.target.value)} maxLength={100} placeholder="Operating Systems" />
                  <datalist id="topic-list">{(topics.data?.topics ?? []).map((t) => <option key={t} value={t} />)}</datalist>
                </Field>
                <Field label="Maximum marks" htmlFor="q-marks">
                  <Input id="q-marks" type="number" min={0.5} max={1000} step={0.5} value={form.max_marks} onChange={(e) => set("max_marks", e.target.value)} />
                </Field>
              </div>
              <div>
                <span className="label">Difficulty</span>
                <Segmented label="Difficulty" value={form.difficulty} onChange={(v) => set("difficulty", v)}
                  options={[{ value: "easy", label: "Easy" }, { value: "medium", label: "Medium" }, { value: "hard", label: "Hard" }]} />
              </div>
            </div>
          </Card>

          <Card>
            <CardHeader title="Answer key" subtitle="Write it yourself or let the AI draft one for you to edit."
              action={<Button type="button" variant="secondary" size="sm" onClick={draft} loading={drafting} disabled={form.text.trim().length < 5}
                icon={<Sparkles className="size-4" />}>Draft with AI</Button>} />
            {draftError && <Alert tone="bad" className="mb-4" title="Could not draft an answer">{draftError}</Alert>}
            {form.reference_is_ai && <Alert tone="info" className="mb-4">This reference was drafted by AI. Read it carefully — the grader treats it as correct.</Alert>}
            <div className="space-y-5">
              <Field label="Reference (model) answer" htmlFor="q-ref" optional hint="Without one, the AI uses its own knowledge — less consistent, so add one when you can.">
                <Textarea id="q-ref" value={form.reference_answer} onChange={(e) => set("reference_answer", e.target.value)} className="min-h-40" maxLength={20000} />
              </Field>
              <div>
                <span className="label">Key points <span className="font-normal text-muted">(what a full-marks answer must contain)</span></span>
                <KeyPointsEditor value={form.key_points} onChange={(v) => set("key_points", v)} />
              </div>
              <Field label="Marking notes" htmlFor="q-notes" optional hint="Extra guidance for the grader, e.g. “Accept Banker's algorithm as an example of avoidance.”">
                <Textarea id="q-notes" value={form.notes} onChange={(e) => set("notes", e.target.value)} maxLength={8000} />
              </Field>
            </div>
          </Card>
        </div>

        <div className="space-y-6">
          <Card>
            <CardHeader title="Availability" />
            <Toggle checked={form.is_practice} onChange={(v) => set("is_practice", v)} label="Open for practice"
              description="Students can answer it any time from the Practice page." />
          </Card>
          <Card>
            <CardHeader title="Rubric weights" />
            <Toggle checked={form.custom_weights} onChange={(v) => set("custom_weights", v)} label="Custom weights"
              description="Off = the standard placement rubric." />
            {form.custom_weights && <div className="mt-5"><WeightsEditor value={form.weights} onChange={(v) => set("weights", v)} /></div>}
          </Card>
          {error && <Alert tone="bad">{error}</Alert>}
          <Button type="submit" size="lg" className="w-full" loading={saving} disabled={invalid} icon={<Save className="size-4" />}>
            {editing ? "Save changes" : "Create question"}
          </Button>
          {editing && existing.data && (
            <p className="text-center text-xs text-muted">Changes apply to answers graded from now on; existing scores are kept.</p>
          )}
        </div>
      </form>

      {editing && !!answers.data?.attempts.length && (
        <Card className="mt-6">
          <CardHeader title="Recent answers to this question" />
          <AttemptList attempts={answers.data.attempts} base="/teach/attempts" showStudent />
        </Card>
      )}
    </>
  );
}
