import { History as HistoryIcon } from "lucide-react";
import { AttemptList } from "../../components/evaluation/AttemptList";
import { Card, EmptyState, ErrorState, LinkButton, PageHeader, PageSkeleton } from "../../components/ui/primitives";
import { useApi, useDocumentTitle } from "../../lib/hooks";
import type { AttemptListItem } from "../../lib/types";

export default function History() {
  useDocumentTitle("My answers");
  const { data, error, loading, reload } = useApi<{ attempts: AttemptListItem[] }>("/api/attempts?limit=200");
  if (loading) return <PageSkeleton />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  const attempts = data?.attempts ?? [];
  return (
    <>
      <PageHeader icon={<HistoryIcon />} title="My answers" subtitle="Every graded answer, newest first. Open one to see the full feedback." />
      {attempts.length === 0 ? (
        <EmptyState icon={<HistoryIcon className="size-5" />} title="Nothing here yet" action={<LinkButton to="/app/practice">Start practising</LinkButton>}>
          Answers you submit from assignments and practice appear here.
        </EmptyState>
      ) : (
        <Card padded={false} className="px-3 py-1 sm:px-4"><AttemptList attempts={attempts} base="/app/attempts" /></Card>
      )}
    </>
  );
}
