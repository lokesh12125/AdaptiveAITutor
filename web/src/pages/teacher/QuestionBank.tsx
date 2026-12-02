import { Archive, ChevronRight, FilePlus2, LibraryBig, Search, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Input, Segmented, Select, Toggle } from "../../components/ui/form";
import { Badge, Card, EmptyState, ErrorState, LinkButton, PageHeader, PageSkeleton, Toolbar } from "../../components/ui/primitives";
import { DIFFICULTY, plural } from "../../lib/format";
import { useApi, useDocumentTitle } from "../../lib/hooks";
import type { Difficulty, Question } from "../../lib/types";

function QuestionBadges({ q }: { q: Question }) {
  return (
    <>
      {q.is_practice ? <Badge tone="ok">Practice</Badge> : <Badge tone="neutral">Assignments only</Badge>}
      {q.reference_is_ai && <Badge tone="info"><Sparkles className="size-3" />AI reference</Badge>}
      {!q.reference_answer && <Badge tone="warn">No reference</Badge>}
      {q.is_archived && <Badge tone="neutral"><Archive className="size-3" />Archived</Badge>}
    </>
  );
}

export default function QuestionBank() {
  useDocumentTitle("Question bank");
  const [topic, setTopic] = useState("");
  const [difficulty, setDifficulty] = useState<"" | Difficulty>("");
  const [search, setSearch] = useState("");
  const [debounced, setDebounced] = useState("");
  const [archived, setArchived] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setDebounced(search.trim()), 300);
    return () => clearTimeout(t);
  }, [search]);

  const params = new URLSearchParams();
  if (topic) params.set("topic", topic);
  if (difficulty) params.set("difficulty", difficulty);
  if (debounced) params.set("q", debounced);
  if (archived) params.set("include_archived", "true");
  const { data, error, loading, reload } = useApi<{ count: number; questions: Question[] }>(`/api/questions?${params}`);
  const topics = useApi<{ topics: string[] }>("/api/topics");
  const questions = data?.questions ?? [];

  return (
    <>
      <PageHeader icon={<LibraryBig />} title="Question bank" subtitle="Interview questions with reference answers and key points. Use them in assignments or open them for practice."
        actions={<LinkButton to="/teach/questions/new" icon={<FilePlus2 className="size-4" />}>New question</LinkButton>} />

      <Toolbar>
        <div className="relative min-w-0 basis-full @5xl:min-w-64 @5xl:flex-1 @5xl:basis-0">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted" />
          <Input placeholder="Search question text" value={search} onChange={(e) => setSearch(e.target.value)} className="pl-10" aria-label="Search" />
        </div>
        <Select value={topic} onChange={(e) => setTopic(e.target.value)} className="@3xl:w-64" aria-label="Topic">
          <option value="">All topics</option>
          {(topics.data?.topics ?? []).map((t) => <option key={t}>{t}</option>)}
        </Select>
        <div className="overflow-x-auto">
          <Segmented label="Difficulty" value={difficulty} onChange={setDifficulty}
            options={[{ value: "", label: "All" }, { value: "easy", label: "Easy" }, { value: "medium", label: "Medium" }, { value: "hard", label: "Hard" }]} />
        </div>
        <div className="@3xl:ml-auto"><Toggle checked={archived} onChange={setArchived} label="Show archived" /></div>
      </Toolbar>

      {loading ? <PageSkeleton /> : error ? <ErrorState message={error} onRetry={reload} /> : !questions.length ? (
        <EmptyState icon={<LibraryBig />} title="No questions found" action={<LinkButton to="/teach/questions/new">Add a question</LinkButton>}>
          Try other filters, add your first question, or load the sample bank with <code className="font-mono text-ink-2">python scripts/manage.py seed-questions</code>.
        </EmptyState>
      ) : (
        <Card padded={false} className="overflow-hidden">
          {/* Wide: table */}
          <table className="hidden w-full text-sm @4xl:table">
            <thead className="border-b border-line bg-surface-2/60 text-left text-xs font-bold uppercase tracking-wider text-muted">
              <tr>
                <th className="px-6 py-3.5">Question</th><th className="px-4 py-3.5">Topic</th><th className="px-4 py-3.5">Level</th>
                <th className="px-4 py-3.5 text-right">Marks</th><th className="px-4 py-3.5 text-right">Answers</th><th className="w-10 px-4 py-3.5" />
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {questions.map((q) => (
                <tr key={q.id} className="group transition hover:bg-surface-2/60">
                  <td className="max-w-xl px-6 py-4">
                    <Link to={`/teach/questions/${q.id}`} className="line-clamp-2 font-semibold text-ink group-hover:text-brand">{q.text}</Link>
                    <div className="mt-1.5 flex flex-wrap gap-1.5"><QuestionBadges q={q} /></div>
                  </td>
                  <td className="px-4 py-4 text-muted">{q.topic}</td>
                  <td className="px-4 py-4"><Badge tone={DIFFICULTY[q.difficulty].tone}>{DIFFICULTY[q.difficulty].label}</Badge></td>
                  <td className="px-4 py-4 text-right font-mono font-semibold text-ink-2">{q.max_marks}</td>
                  <td className="px-4 py-4 text-right font-mono text-ink-2">{q.attempts ?? 0}</td>
                  <td className="px-4 py-4"><Link to={`/teach/questions/${q.id}`} aria-label="Edit"><ChevronRight className="size-4 text-muted group-hover:text-brand" /></Link></td>
                </tr>
              ))}
            </tbody>
          </table>
          {/* Narrow: cards */}
          <ul className="divide-y divide-line @4xl:hidden">
            {questions.map((q) => (
              <li key={q.id}>
                <Link to={`/teach/questions/${q.id}`} className="block px-5 py-4 transition hover:bg-surface-2/60">
                  <div className="flex flex-wrap items-center gap-1.5 text-xs">
                    <span className="font-semibold text-muted">{q.topic}</span>
                    <Badge tone={DIFFICULTY[q.difficulty].tone}>{DIFFICULTY[q.difficulty].label}</Badge>
                  </div>
                  <p className="mt-1.5 font-semibold leading-snug text-ink">{q.text}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs text-muted">
                    <QuestionBadges q={q} />
                    <span className="ml-auto whitespace-nowrap">{q.max_marks} marks · {plural(q.attempts ?? 0, "answer")}</span>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
          <p className="border-t border-line bg-surface-2/40 px-6 py-3 text-xs font-medium text-muted">{plural(data!.count, "question")}</p>
        </Card>
      )}
    </>
  );
}
