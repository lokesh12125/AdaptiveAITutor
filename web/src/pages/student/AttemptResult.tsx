import { ArrowLeft, Download, RotateCcw } from "lucide-react";
import { useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { EvaluationResult } from "../../components/evaluation/EvaluationResult";
import { useToast } from "../../components/ui/overlay";
import { Alert, Badge, Button, Card, ErrorState, LinkButton, PageSkeleton } from "../../components/ui/primitives";
import { download } from "../../lib/api";
import { DIFFICULTY, formatDate } from "../../lib/format";
import { useApi, useDocumentTitle } from "../../lib/hooks";
import type { AttemptDetail } from "../../lib/types";

export default function AttemptResult() {
  const { attemptId } = useParams();
  const location = useLocation();
  const toast = useToast();
  const duplicate = (location.state as { duplicate?: boolean } | null)?.duplicate;
  const { data, error, loading, reload } = useApi<AttemptDetail>(`/api/attempts/${attemptId}`);
  const [downloading, setDownloading] = useState(false);
  useDocumentTitle("Result");

  if (loading) return <PageSkeleton />;
  if (error || !data) return <ErrorState message={error ?? "Not found"} onRetry={reload} />;
  const q = data.question;
  const e = data.evaluation;

  async function getPdf() {
    setDownloading(true);
    try {
      await download(`/api/evaluations/${e.id}/report.pdf`, `explaingrade-result-${data!.id.slice(0, 8)}.pdf`);
    } catch (err) {
      toast((err as Error).message, "bad");
    } finally {
      setDownloading(false);
    }
  }

  return (
    <div className="space-y-6">
      <Link to={data.assignment ? `/app/assignments/${data.assignment.id}` : "/app/history"} className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink">
        <ArrowLeft className="size-4" /> {data.assignment ? data.assignment.title : "My answers"}
      </Link>
      {duplicate && <Alert tone="info" title="Same answer as before">You submitted exactly this text already, so here is the earlier result. Nothing was re-graded.</Alert>}

      <Card>
        <div className="flex flex-col gap-4 @xl:flex-row @xl:items-start @xl:justify-between">
          <div className="min-w-0">
            <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
              <Badge tone="brand">{q.topic}</Badge>
              <Badge tone={DIFFICULTY[q.difficulty].tone}>{DIFFICULTY[q.difficulty].label}</Badge>
              <span className="text-muted">Attempt {data.attempt_number} · {formatDate(data.created_at)}</span>
            </div>
            <h1 className="text-lg font-semibold leading-snug text-ink sm:text-xl">{q.text}</h1>
          </div>
          <div className="flex shrink-0 gap-2">
            <Button variant="secondary" size="sm" onClick={getPdf} loading={downloading} icon={<Download className="size-4" />}>PDF</Button>
            {!data.assignment && <LinkButton to={`/app/practice/${q.id}`} size="sm" icon={<RotateCcw className="size-4" />}>Try again</LinkButton>}
          </div>
        </div>
      </Card>

      <EvaluationResult scores={e.scores} feedback={e.feedback} answer={data.answer} review={e.review}
        needsReview={e.needs_review} reviewReasons={e.review_reasons} />
    </div>
  );
}
