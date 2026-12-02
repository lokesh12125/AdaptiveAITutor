import { ArrowLeft, Info } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AnswerComposer, GradingProgress } from "../../components/evaluation/AnswerComposer";
import { clearDraft } from "../../lib/drafts";
import { Alert, Badge, Card, ErrorState, PageSkeleton } from "../../components/ui/primitives";
import { api, ApiError } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { DIFFICULTY } from "../../lib/format";
import { useApi, useDocumentTitle } from "../../lib/hooks";
import type { Assignment, AttemptDetail, Question } from "../../lib/types";

/** Answer one question, from an assignment or from practice. */
export default function AnswerQuestion() {
  const { assignmentId, questionId } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const assignment = useApi<Assignment>(assignmentId ? `/api/student/assignments/${assignmentId}` : null);
  const practice = useApi<{ questions: Question[] }>(assignmentId ? null : "/api/practice/questions");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<{ status: number; message: string } | null>(null);

  const question = assignmentId
    ? assignment.data?.questions?.find((q) => q.id === questionId)
    : practice.data?.questions.find((q) => q.id === questionId);
  useDocumentTitle(question ? "Answer question" : "Question");

  if (assignment.loading || practice.loading) return <PageSkeleton />;
  const loadError = assignment.error || practice.error;
  if (loadError) return <ErrorState message={loadError} />;
  if (!question) return <ErrorState message="This question is not available." />;

  const backTo = assignmentId ? `/app/assignments/${assignmentId}` : "/app/practice";
  const closed = !!assignment.data?.is_overdue;
  const locked = !!(assignment.data && question.my_attempt && !assignment.data.allow_resubmission);

  const draftKey = `${user?.id ?? "anon"}:${assignmentId ?? "practice"}:${questionId}`;

  async function submit(answer: string) {
    setPending(true);
    setError(null);
    const path = assignmentId
      ? `/api/student/assignments/${assignmentId}/questions/${questionId}/attempts`
      : `/api/practice/questions/${questionId}/attempts`;
    try {
      const result = await api.post<{ attempt: AttemptDetail; duplicate: boolean }>(path, { answer });
      clearDraft(draftKey);
      navigate(`/app/attempts/${result.attempt.id}`, { state: { duplicate: result.duplicate, fresh: !result.duplicate } });
    } catch (err) {
      const status = err instanceof ApiError ? err.status : 0;
      setError({ status, message: (err as Error).message });
      setPending(false);
    }
  }

  const tips = [
    ["Correctness", "Get the core facts and definitions right."],
    ["Completeness", "Cover every key idea the question asks for."],
    ["Depth", "Explain why and how, not just what."],
    ["Examples", "A concrete example or use case earns marks."],
  ];

  return (
    <div>
      <Link to={backTo} className="mb-5 inline-flex items-center gap-1.5 text-sm font-medium text-muted hover:text-ink">
        <ArrowLeft className="size-4" /> {assignment.data ? assignment.data.title : "Practice"}
      </Link>
      <div className="grid grid-cols-1 items-start gap-6 @5xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <div className="space-y-5 @5xl:sticky @5xl:top-24">
          <Card className="relative overflow-hidden">
            <div aria-hidden className="aurora pointer-events-none absolute inset-0 opacity-70" />
            <div className="relative">
              <div className="mb-4 flex flex-wrap items-center gap-2">
                <Badge tone="brand">{question.topic}</Badge>
                <Badge tone={DIFFICULTY[question.difficulty].tone}>{DIFFICULTY[question.difficulty].label}</Badge>
                <Badge tone="neutral">{question.max_marks} marks</Badge>
              </div>
              <p className="text-xs font-bold uppercase tracking-[0.12em] text-muted">Question</p>
              <h1 className="mt-1.5 text-xl font-bold leading-snug text-ink sm:text-2xl">{question.text}</h1>
            </div>
          </Card>
          <Card className="hidden @5xl:block">
            <p className="flex items-center gap-2 text-sm font-bold text-ink"><Info className="size-4 text-brand" /> How it's marked</p>
            <ul className="mt-3 space-y-2.5">
              {tips.map(([title, text]) => (
                <li key={title} className="flex gap-2.5 text-sm"><span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-brand" />
                  <span><b className="font-semibold text-ink-2">{title}:</b> <span className="text-muted">{text}</span></span></li>
              ))}
            </ul>
            <p className="mt-4 rounded-xl bg-surface-2 px-3 py-2.5 text-xs leading-relaxed text-muted">Length alone earns nothing. Copied, off-topic or vague answers are capped.</p>
          </Card>
        </div>

        <div className="min-w-0">
          {pending && <GradingProgress />}
          {/* Kept mounted while grading so the text survives a failed request. */}
          <div className={pending ? "hidden" : undefined}>
            <Card>
              {error && (
                <Alert tone="bad" className="mb-5" title={
                  error.status === 503 ? "AI grading is unavailable" : error.status === 429 ? "Slow down a little" : error.status === 409 ? "Already submitted" : "Your answer was not graded"
                }>
                  {error.message}
                  {error.status === 503 && <p className="mt-1">Your answer is still here and no score was produced. Please tell your teacher.</p>}
                </Alert>
              )}
              <AnswerComposer onSubmit={submit} pending={pending} disabled={closed || locked} draftKey={closed || locked ? undefined : draftKey}
                disabledReason={closed ? "This assignment is closed." : locked ? "You have already answered this question." : undefined} />
              <p className="mt-4 flex gap-2 text-xs text-muted @5xl:hidden">
                <Info className="mt-0.5 size-3.5 shrink-0" />
                Graded on correctness, completeness, depth, relevance, clarity, examples and originality. Length alone earns nothing.
              </p>
            </Card>
          </div>
        </div>
      </div>
    </div>
  );
}
