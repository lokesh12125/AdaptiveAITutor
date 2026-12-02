import { ArrowRight, CheckCircle2, Search, Target } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Input, Segmented, Select } from "../../components/ui/form";
import { Badge, EmptyState, ErrorState, PageHeader, PageSkeleton, Toolbar } from "../../components/ui/primitives";
import { cx, DIFFICULTY, percentTone, plural, toneText } from "../../lib/format";
import { useApi, useDocumentTitle } from "../../lib/hooks";
import type { AttemptListItem, Difficulty, Question } from "../../lib/types";

export default function Practice() {
  useDocumentTitle("Practice");
  const [params, setParams] = useSearchParams();
  const topic = params.get("topic") ?? "";
  const setTopic = (value: string) => setParams((prev) => {
    const next = new URLSearchParams(prev);
    if (value) next.set("topic", value); else next.delete("topic");
    return next;
  }, { replace: true });
  const [difficulty, setDifficulty] = useState<"" | Difficulty>("");
  const [search, setSearch] = useState("");
  const query = new URLSearchParams();
  if (topic) query.set("topic", topic);
  if (difficulty) query.set("difficulty", difficulty);
  const questions = useApi<{ questions: Question[] }>(`/api/practice/questions?${query}`);
  const topics = useApi<{ topics: string[] }>("/api/topics");
  const history = useApi<{ attempts: AttemptListItem[] }>("/api/attempts?limit=200");

  const best = useMemo(() => {
    const map: Record<string, number> = {};
    for (const a of history.data?.attempts ?? []) {
      if (a.assignment_id || a.percentage === null) continue;
      map[a.question_id] = Math.max(map[a.question_id] ?? 0, a.percentage);
    }
    return map;
  }, [history.data]);

  const list = (questions.data?.questions ?? []).filter((q) => !search || q.text.toLowerCase().includes(search.toLowerCase()));

  return (
    <>
      <PageHeader icon={<Target />} title="Practice" subtitle="Real placement interview questions across topics. Answer as often as you like — your best score is kept." />
      <Toolbar>
        <div className="relative min-w-0 basis-full @5xl:min-w-64 @5xl:flex-1 @5xl:basis-0">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted" />
          <Input placeholder="Search questions" value={search} onChange={(e) => setSearch(e.target.value)} className="pl-10" aria-label="Search questions" />
        </div>
        <Select value={topic} onChange={(e) => setTopic(e.target.value)} className="@3xl:w-64" aria-label="Topic">
          <option value="">All topics</option>
          {(topics.data?.topics ?? []).map((t) => <option key={t}>{t}</option>)}
        </Select>
        <div className="overflow-x-auto">
          <Segmented label="Difficulty" value={difficulty} onChange={setDifficulty}
            options={[{ value: "", label: "All" }, { value: "easy", label: "Easy" }, { value: "medium", label: "Medium" }, { value: "hard", label: "Hard" }]} />
        </div>
      </Toolbar>
      {!questions.loading && !questions.error && list.length > 0 && (
        <p className="mb-4 text-sm font-medium text-muted">{plural(list.length, "question")}{topic ? ` in ${topic}` : ""}</p>
      )}

      {questions.loading ? <PageSkeleton /> : questions.error ? <ErrorState message={questions.error} onRetry={questions.reload} /> : list.length === 0 ? (
        <EmptyState icon={<Target />} title="No practice questions match">
          Try another topic or difficulty. Teachers add practice questions from the question bank.
        </EmptyState>
      ) : (
        <ul className="grid grid-cols-1 gap-4 @2xl:grid-cols-2 @6xl:grid-cols-3">
          {list.map((q) => {
            const score = best[q.id];
            return (
              <li key={q.id}>
                <Link to={`/app/practice/${q.id}`} className="card card-interactive group flex h-full flex-col p-5 sm:p-6">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <Badge tone="brand">{q.topic}</Badge>
                    <Badge tone={DIFFICULTY[q.difficulty].tone}>{DIFFICULTY[q.difficulty].label}</Badge>
                    {score !== undefined && (
                      <span className={cx("ml-auto inline-flex items-center gap-1 font-semibold", toneText[percentTone(score)])}>
                        <CheckCircle2 className="size-3.5" /> Best {Math.round(score)}%
                      </span>
                    )}
                  </div>
                  <p className="mt-4 flex-1 text-[1.0625rem] font-semibold leading-snug text-ink group-hover:text-brand">{q.text}</p>
                  <span className="mt-5 inline-flex items-center gap-1 border-t border-line pt-4 text-sm font-semibold text-brand">
                    {score !== undefined ? "Answer again" : "Answer"} <ArrowRight className="size-4 transition group-hover:translate-x-0.5" />
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </>
  );
}
