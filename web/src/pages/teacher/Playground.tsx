import { FlaskConical, Wand2 } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { GradingProgress } from "../../components/evaluation/AnswerComposer";
import { EvaluationResult } from "../../components/evaluation/EvaluationResult";
import { KeyPointsEditor } from "../../components/evaluation/RubricFields";
import { Field, Input, Segmented, Select, Textarea } from "../../components/ui/form";
import { Alert, Button, Card, CardHeader, PageHeader } from "../../components/ui/primitives";
import { api, ApiError } from "../../lib/api";
import { wordCount } from "../../lib/format";
import { useDocumentTitle } from "../../lib/hooks";
import sample from "../../lib/sample.json";
import type { Difficulty, Feedback, Scores } from "../../lib/types";

interface EvaluateResponse {
  scores: Scores;
  feedback: Feedback;
  student_answer: string;
  warnings?: string[];
  model_answer_generated?: boolean;
}

/** Grade any answer without creating an assignment — for teachers to test the rubric. */
export default function Playground() {
  useDocumentTitle("Try the grader");
  const [form, setForm] = useState({
    question: "", model_answer: "", key_points: [] as string[], topic: "", difficulty: "medium" as Difficulty, max_marks: "10", student_answer: "",
  });
  const [result, setResult] = useState<EvaluateResponse | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<{ status: number; message: string } | null>(null);
  const resultRef = useRef<HTMLDivElement>(null);
  const set = <K extends keyof typeof form>(key: K, value: (typeof form)[K]) => setForm((f) => ({ ...f, [key]: value }));

  function loadSample(name: string) {
    const answer = sample.answers.find((a) => a.name === name);
    setForm({
      question: sample.question, model_answer: sample.reference_answer, key_points: [...sample.key_points], topic: sample.topic,
      difficulty: sample.difficulty as Difficulty, max_marks: String(sample.max_marks), student_answer: answer?.answer ?? "",
    });
    setResult(null);
    setError(null);
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setPending(true);
    setError(null);
    setResult(null);
    try {
      const data = await api.post<EvaluateResponse>("/evaluate", {
        question: form.question.trim(), student_answer: form.student_answer, model_answer: form.model_answer.trim() || null,
        key_points: form.key_points.map((p) => p.trim()).filter(Boolean), topic: form.topic.trim() || null,
        difficulty: form.difficulty, max_marks: Number(form.max_marks) || 10,
      });
      setResult(data);
      setTimeout(() => resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
    } catch (err) {
      setError({ status: err instanceof ApiError ? err.status : 0, message: (err as Error).message });
    } finally {
      setPending(false);
    }
  }

  const invalid = form.question.trim().length < 5 || wordCount(form.student_answer) < 1;

  return (
    <>
      <PageHeader icon={<FlaskConical />} title="Try the grader" subtitle="Grade any answer on the rubric — useful for checking a question's answer key before you assign it."
        actions={
          <Select aria-label="Load a sample answer" value="" onChange={(e) => e.target.value && loadSample(e.target.value)} className="w-64">
            <option value="">Load a sample answer…</option>
            {sample.answers.map((a) => <option key={a.name} value={a.name}>Deadlock · {a.name}</option>)}
          </Select>
        } />

      <form onSubmit={submit} className="grid grid-cols-1 gap-6 @4xl:grid-cols-2">
        <Card>
          <CardHeader title="Question & answer key" />
          <div className="space-y-4">
            <Field label="Question" htmlFor="p-q"><Textarea id="p-q" value={form.question} onChange={(e) => set("question", e.target.value)} maxLength={4000} /></Field>
            <div className="grid grid-cols-1 gap-4 @lg:grid-cols-2">
              <Field label="Topic" htmlFor="p-topic" optional><Input id="p-topic" value={form.topic} onChange={(e) => set("topic", e.target.value)} maxLength={100} /></Field>
              <Field label="Max marks" htmlFor="p-marks"><Input id="p-marks" type="number" min={1} max={1000} value={form.max_marks} onChange={(e) => set("max_marks", e.target.value)} /></Field>
            </div>
            <div><span className="label">Difficulty</span>
              <Segmented label="Difficulty" value={form.difficulty} onChange={(v) => set("difficulty", v)}
                options={[{ value: "easy", label: "Easy" }, { value: "medium", label: "Medium" }, { value: "hard", label: "Hard" }]} /></div>
            <Field label="Reference answer" htmlFor="p-ref" optional hint="Leave empty to let the AI use its own knowledge.">
              <Textarea id="p-ref" value={form.model_answer} onChange={(e) => set("model_answer", e.target.value)} className="min-h-32" maxLength={20000} />
            </Field>
            <div><span className="label">Key points <span className="font-normal text-muted">(optional)</span></span>
              <KeyPointsEditor value={form.key_points} onChange={(v) => set("key_points", v)} /></div>
          </div>
        </Card>
        <Card className="flex flex-col">
          <CardHeader title="Student answer" />
          <Textarea aria-label="Student answer" value={form.student_answer} onChange={(e) => set("student_answer", e.target.value)} className="min-h-72 flex-1 text-[1rem]" maxLength={20000} />
          <p className="mt-2 text-xs text-muted">{wordCount(form.student_answer)} words · {form.student_answer.length} characters</p>
          {error && (
            <Alert tone="bad" className="mt-4" title={error.status === 503 ? "AI grading is unavailable" : "Not graded"}>{error.message}</Alert>
          )}
          <Button type="submit" size="lg" className="mt-4" loading={pending} disabled={invalid} icon={<Wand2 className="size-4" />}>Evaluate</Button>
          <p className="mt-3 flex gap-2 text-xs text-muted"><FlaskConical className="size-3.5 shrink-0" />Results are saved to the evaluation history like any other answer.</p>
        </Card>
      </form>

      <div ref={resultRef} className="mt-8 scroll-mt-20">
        {pending && <GradingProgress />}
        {result && (
          <div className="space-y-4">
            {result.warnings?.map((w) => <Alert key={w} tone="warn">{w}</Alert>)}
            {result.model_answer_generated && <Alert tone="info">No reference answer was given, so the AI wrote its own model answer (shown at the bottom).</Alert>}
            <EvaluationResult scores={result.scores} feedback={result.feedback} answer={result.student_answer} teacherView />
          </div>
        )}
      </div>
    </>
  );
}
