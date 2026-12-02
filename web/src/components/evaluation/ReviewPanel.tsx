import { Check, PencilLine } from "lucide-react";
import { useState } from "react";
import { api } from "../../lib/api";
import { formatDate, formatMarks } from "../../lib/format";
import type { Review } from "../../lib/types";
import { Field, Input, Segmented, Textarea } from "../ui/form";
import { useToast } from "../ui/overlay";
import { Alert, Button, Card, CardHeader } from "../ui/primitives";

/** Teacher approves the AI score or overrides it with marks and a reason. */
export function ReviewPanel({ evaluationId, aiScore, maxMarks, review, onDone }: {
  evaluationId: string; aiScore: number; maxMarks: number; review: Review | null; onDone: (review: Review) => void;
}) {
  const toast = useToast();
  const [action, setAction] = useState<"approve" | "override">(review?.status === "overridden" ? "override" : "approve");
  const current = review?.teacher_score ?? aiScore;
  const [marks, setMarks] = useState(String(Math.round((current / 10) * maxMarks * 100) / 100));
  const [reason, setReason] = useState(review?.teacher_feedback ?? "");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const aiMarks = Math.round((aiScore / 10) * maxMarks * 100) / 100;

  const marksValue = Number(marks);
  const marksInvalid = action === "override" && (marks.trim() === "" || Number.isNaN(marksValue) || marksValue < 0 || marksValue > maxMarks);
  const reasonMissing = action === "override" && reason.trim().length < 5;

  async function submit() {
    setPending(true);
    setError(null);
    try {
      const body = action === "approve"
        ? { action, feedback: reason.trim() || undefined }
        : { action, teacher_marks: marksValue, feedback: reason.trim() };
      const result = await api.post<Review>(`/api/evaluations/${evaluationId}/review`, body);
      toast(action === "approve" ? "AI score approved." : `Score set to ${formatMarks(marksValue)} / ${formatMarks(maxMarks)}.`);
      onDone(result);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setPending(false);
    }
  }

  return (
    <Card>
      <CardHeader title="Teacher review" subtitle={`AI score: ${formatMarks(aiMarks)} / ${formatMarks(maxMarks)} marks`} />
      {(review?.status === "approved" || review?.status === "overridden") && (
        <Alert tone={review.status === "approved" ? "ok" : "brand"} className="mb-4">
          {review.status === "approved" ? "Approved" : "Overridden"} by {review.reviewed_by ?? "a teacher"} · {formatDate(review.reviewed_at)}
        </Alert>
      )}
      <div className="space-y-4">
        <Segmented label="Review action" value={action} onChange={setAction}
          options={[{ value: "approve", label: "Approve AI score" }, { value: "override", label: "Override" }]} />
        {action === "override" && (
          <Field label={`New marks (0–${formatMarks(maxMarks)})`} htmlFor="teacher-marks" error={marksInvalid ? `Enter a number from 0 to ${formatMarks(maxMarks)}.` : null}>
            <Input id="teacher-marks" type="number" inputMode="decimal" min={0} max={maxMarks} step={0.25} value={marks} onChange={(e) => setMarks(e.target.value)} />
          </Field>
        )}
        <Field label={action === "override" ? "Reason (shown to the student)" : "Comment for the student"} htmlFor="teacher-reason"
          optional={action === "approve"} error={reasonMissing && reason.length > 0 ? "Give a short reason (5+ characters)." : null}
          hint={action === "override" ? "Required. Explain what the AI missed or over-credited." : undefined}>
          <Textarea id="teacher-reason" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={4000} className="min-h-24" />
        </Field>
        {error && <Alert tone="bad">{error}</Alert>}
        <Button onClick={submit} loading={pending} disabled={marksInvalid || reasonMissing} className="w-full"
          icon={action === "approve" ? <Check className="size-4" /> : <PencilLine className="size-4" />}>
          {action === "approve" ? "Approve score" : "Save override"}
        </Button>
        <p className="text-xs text-muted">Reviewed answers are used as graded examples for future answers to the same question.</p>
      </div>
    </Card>
  );
}
