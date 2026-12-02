import { TrendingUp } from "lucide-react";
import { Meter, Sparkline, StackedBar } from "../../components/ui/charts";
import { Card, CardHeader, EmptyState, ErrorState, LinkButton, PageHeader, PageSkeleton, Stat } from "../../components/ui/primitives";
import { VERDICTS } from "../../lib/format";
import { useApi, useDocumentTitle } from "../../lib/hooks";
import type { StudentProgress, Verdict } from "../../lib/types";

export function verdictParts(verdicts: Partial<Record<Verdict, number>>) {
  return (Object.keys(VERDICTS) as Verdict[]).map((v) => ({ label: VERDICTS[v].label, value: verdicts[v] ?? 0, tone: VERDICTS[v].tone }));
}

export default function Progress() {
  useDocumentTitle("Progress");
  const { data, error, loading, reload } = useApi<StudentProgress>("/api/student/progress");
  if (loading) return <PageSkeleton />;
  if (error || !data) return <ErrorState message={error ?? "No data"} onRetry={reload} />;

  if (data.answered === 0) {
    return (
      <>
        <PageHeader icon={<TrendingUp />} title="Progress" />
        <EmptyState icon={<TrendingUp className="size-5" />} title="No graded answers yet" action={<LinkButton to="/app/practice">Answer your first question</LinkButton>}>
          Once you have answered a few questions, you'll see your strongest and weakest topics here.
        </EmptyState>
      </>
    );
  }

  return (
    <>
      <PageHeader icon={<TrendingUp />} title="Progress" subtitle="Based on your latest answer to each question." />
      <div className="grid grid-cols-3 gap-3 sm:gap-4">
        <Stat label="Average" value={data.average === null ? "—" : `${Math.round(data.average)}%`} />
        <Stat label="Questions answered" value={data.answered} tone="info" />
        <Stat label="Total attempts" value={data.attempts} tone="neutral" />
      </div>
      <div className="grid-cols-1 mt-6 grid gap-6 @4xl:grid-cols-2">
        <Card>
          <CardHeader title="By topic" subtitle="Weakest first — that's where to practise next." />
          <ul className="space-y-4">
            {data.topics.map((t) => (
              <li key={t.topic}>
                <div className="mb-1.5 flex items-baseline justify-between text-sm">
                  <span className="font-medium text-ink">{t.topic}</span>
                  <span className="text-muted"><b className="text-ink">{Math.round(t.average)}%</b> · {t.answered} answered</span>
                </div>
                <Meter value={t.average} max={100} label={`${t.topic} average`} />
              </li>
            ))}
          </ul>
        </Card>
        <div className="space-y-6">
          <Card>
            <CardHeader title="Recent trend" subtitle="Your last 20 answers" />
            <Sparkline values={data.recent.map((r) => r.percentage ?? 0)} />
          </Card>
          <Card>
            <CardHeader title="Verdicts" subtitle="How your answers were classified" />
            <StackedBar parts={verdictParts(data.verdicts)} />
          </Card>
        </div>
      </div>
    </>
  );
}
