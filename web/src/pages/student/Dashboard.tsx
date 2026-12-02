import {
  ArrowRight, Award, BookOpen, CalendarClock, ClipboardList, Compass, Flame, Gauge, History, PenLine, Sparkles, Target, TrendingDown,
  TrendingUp,
} from "lucide-react";
import { Link } from "react-router-dom";
import { AttemptList } from "../../components/evaluation/AttemptList";
import { Meter, ScoreRing, Sparkline } from "../../components/ui/charts";
import { Badge, Card, CardHeader, ErrorState, PageSkeleton, Stat } from "../../components/ui/primitives";
import { useAuth } from "../../lib/auth";
import { DIFFICULTY, formatDate, plural } from "../../lib/format";
import { useApi, useDocumentTitle } from "../../lib/hooks";
import type { Assignment, AttemptListItem, Question, RubricDefinition, StudentProgress } from "../../lib/types";

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

function titleCase(name: string) {
  return name.toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase());
}

/** A spread of practice questions across topics, easiest first. */
function recommend(questions: Question[], answered: Set<string>, count = 4) {
  const order = { easy: 0, medium: 1, hard: 2 } as const;
  const fresh = questions.filter((q) => !answered.has(q.id)).sort((a, b) => order[a.difficulty] - order[b.difficulty]);
  const picked: Question[] = [];
  const topics = new Set<string>();
  for (const q of fresh) if (!topics.has(q.topic) && picked.length < count) { picked.push(q); topics.add(q.topic); }
  for (const q of fresh) if (!picked.includes(q) && picked.length < count) picked.push(q);
  return picked;
}

export default function StudentDashboard() {
  useDocumentTitle("Dashboard");
  const { user } = useAuth();
  const progress = useApi<StudentProgress>("/api/student/progress");
  const assignments = useApi<{ assignments: Assignment[] }>("/api/student/assignments");
  const attempts = useApi<{ attempts: AttemptListItem[] }>("/api/attempts?limit=6");
  const practice = useApi<{ questions: Question[] }>("/api/practice/questions");
  const rubric = useApi<RubricDefinition>("/api/rubric");

  if (progress.loading || assignments.loading) return <PageSkeleton />;
  if (progress.error) return <ErrorState message={progress.error} onRetry={progress.reload} />;

  const p = progress.data!;
  const open = (assignments.data?.assignments ?? []).filter((a) => !a.is_overdue && (a.answered ?? 0) < a.question_count);
  const firstName = titleCase(user?.display_name.split(" ")[0] ?? "");
  const weakest = p.weakest && p.weakest !== p.strongest ? p.weakest : null;
  const isNew = p.answered === 0;
  const answeredIds = new Set((attempts.data?.attempts ?? []).map((a) => a.question_id));
  const questions = practice.data?.questions ?? [];
  const picks = recommend(questions, answeredIds);
  const topicCounts = Object.entries(questions.reduce<Record<string, number>>((acc, q) => ({ ...acc, [q.topic]: (acc[q.topic] ?? 0) + 1 }), {}))
    .sort((a, b) => b[1] - a[1]);

  return (
    <div className="space-y-6">
      {/* Welcome banner */}
      <section className="relative overflow-hidden rounded-[1.5rem] bg-brand-gradient p-6 text-white shadow-card-lg sm:p-8 @5xl:p-10">
        <div aria-hidden className="grid-dots absolute inset-0 opacity-20" />
        <div aria-hidden className="absolute -right-24 -top-32 size-[22rem] rounded-full bg-white/10 blur-3xl" />
        <div aria-hidden className="absolute -bottom-40 left-1/3 size-[20rem] rounded-full bg-fuchsia-400/20 blur-3xl" />
        <div className="grid-cols-1 relative grid gap-8 @4xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)] @4xl:items-center">
          <div>
            <p className="text-sm font-semibold text-white/80">{greeting()}, {firstName} 👋</p>
            <h1 className="mt-2 text-[1.75rem] font-extrabold leading-tight tracking-tight sm:text-4xl @6xl:text-5xl">
              {isNew ? "Let's write your first graded answer." : weakest ? `Next up: sharpen ${weakest}.` : "Keep the momentum going."}
            </h1>
            <p className="mt-3 max-w-2xl text-base text-white/85 sm:text-lg">
              {isNew
                ? "Pick any practice question — you'll get a rubric score, the key points you missed and a model answer to compare."
                : `${plural(p.answered, "question")} answered so far${open.length ? ` · ${plural(open.length, "assignment")} waiting for you` : ""}.`}
            </p>
            <div className="mt-6 flex flex-wrap gap-3">
              <Link to={picks[0] ? `/app/practice/${picks[0].id}` : "/app/practice"}
                className="inline-flex h-12 items-center gap-2 rounded-xl bg-white px-6 text-[1rem] font-bold text-[#3b2fc9] shadow-card hover:bg-white/90">
                <Target className="size-5" /> {isNew ? "Answer your first question" : "Practise now"}
              </Link>
              {open.length > 0 ? (
                <Link to={`/app/assignments/${open[0].id}`} className="inline-flex h-12 items-center gap-2 rounded-xl bg-white/15 px-6 text-[1rem] font-bold text-white ring-1 ring-white/25 hover:bg-white/25">
                  Continue “{open[0].title.length > 28 ? `${open[0].title.slice(0, 26)}…` : open[0].title}” <ArrowRight className="size-4" />
                </Link>
              ) : (
                <Link to="/app/practice" className="inline-flex h-12 items-center gap-2 rounded-xl bg-white/15 px-6 text-[1rem] font-bold text-white ring-1 ring-white/25 hover:bg-white/25">
                  Browse all questions <ArrowRight className="size-4" />
                </Link>
              )}
            </div>
          </div>

          {isNew ? (
            <ol className="grid grid-cols-1 gap-3 rounded-3xl bg-white/10 p-4 ring-1 ring-white/20 backdrop-blur sm:p-5">
              {[
                { icon: Compass, title: "Pick a question", text: "From practice or an assignment." },
                { icon: PenLine, title: "Write your answer", text: "In your own words. It saves as you type." },
                { icon: Sparkles, title: "Get examiner feedback", text: "Rubric score, missed points, model answer." },
              ].map(({ icon: Icon, title, text }, i) => (
                <li key={title} className="flex items-center gap-4 rounded-2xl bg-white/10 p-3.5">
                  <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-white text-[#4b3de0]"><Icon className="size-5" /></span>
                  <span className="min-w-0"><span className="block font-bold"><span className="mr-1.5 text-white/60">{i + 1}.</span>{title}</span><span className="text-sm text-white/75">{text}</span></span>
                </li>
              ))}
            </ol>
          ) : (
            <div className="flex items-center gap-5 justify-self-start rounded-3xl bg-white/10 p-5 ring-1 ring-white/20 backdrop-blur @4xl:justify-self-end">
              <div className="rounded-full bg-white p-1.5 [&_div]:!text-[#0e1122]"><ScoreRing percent={p.average ?? 0} size={104} label={`${Math.round(p.average ?? 0)}%`} /></div>
              <div>
                <p className="text-xs font-bold uppercase tracking-wider text-white/70">Your average</p>
                <p className="mt-1 text-white/85">Across your latest answer<br />to each question</p>
                {p.strongest && <p className="mt-2 text-sm text-white/85">Best topic: <b className="text-white">{p.strongest}</b></p>}
              </div>
            </div>
          )}
        </div>
      </section>

      <div className="grid grid-cols-2 gap-3 sm:gap-4 @5xl:grid-cols-4">
        <Stat label="Average score" value={p.average === null ? "—" : `${Math.round(p.average)}%`} icon={<Award />} hint={plural(p.answered, "question") + " answered"} />
        <Stat label="Open assignments" value={open.length} icon={<ClipboardList />} tone="info" hint={open.length ? "Waiting for your answers" : "You're all caught up"} />
        <Stat label="Strongest topic" value={<span className="text-xl">{p.strongest ?? "—"}</span>} icon={<TrendingUp />} tone="ok" hint={p.strongest ? "Your best average" : "Answer a few to find out"} />
        <Stat label="Needs work" value={<span className="text-xl">{weakest ?? "—"}</span>} icon={<TrendingDown />} tone="warn" hint={weakest ? "Practise this next" : "We'll suggest a topic"} />
      </div>

      <div className="grid grid-cols-1 gap-6 @5xl:grid-cols-5">
        {/* Assignments, or recommended practice when there are none */}
        <Card className="@5xl:col-span-3">
          {open.length > 0 ? (
            <>
              <CardHeader title="Due assignments" icon={<CalendarClock className="size-[1.125rem]" />}
                action={<Link to="/app/assignments" className="text-sm font-semibold text-brand hover:underline">View all</Link>} />
              <ul className="space-y-3">
                {open.slice(0, 4).map((a) => {
                  const answered = a.answered ?? 0;
                  return (
                    <li key={a.id}>
                      <Link to={`/app/assignments/${a.id}`} className="group flex items-center gap-4 rounded-2xl border border-line p-4 transition hover:border-brand/40 hover:bg-surface-2/60">
                        <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-info-soft text-info"><ClipboardList className="size-5" /></span>
                        <div className="min-w-0 flex-1">
                          <p className="truncate font-semibold text-ink group-hover:text-brand">{a.title}</p>
                          <p className="mt-0.5 text-sm text-muted">{answered} / {a.question_count} answered · {a.due_at ? `due ${formatDate(a.due_at)}` : "no due date"}</p>
                          <Meter value={answered} max={Math.max(1, a.question_count)} tone="brand" className="mt-2 h-1.5" label="Progress" />
                        </div>
                        <ArrowRight className="size-4 shrink-0 text-muted transition group-hover:translate-x-0.5 group-hover:text-brand" />
                      </Link>
                    </li>
                  );
                })}
              </ul>
              {open.length < 3 && picks.length > 0 && (
                <>
                  <p className="mb-3 mt-6 text-xs font-bold uppercase tracking-wider text-muted">Or warm up with practice</p>
                  <ul className="grid grid-cols-1 gap-3 @2xl:grid-cols-2">
                    {picks.slice(0, 2).map((q) => (
                      <li key={q.id}>
                        <Link to={`/app/practice/${q.id}`} className="group flex h-full flex-col rounded-2xl border border-line p-4 transition hover:-translate-y-0.5 hover:border-brand/40 hover:bg-surface-2/50 hover:shadow-card">
                          <div className="flex flex-wrap items-center gap-1.5"><Badge tone="brand">{q.topic}</Badge><Badge tone={DIFFICULTY[q.difficulty].tone}>{DIFFICULTY[q.difficulty].label}</Badge></div>
                          <p className="mt-3 flex-1 font-semibold leading-snug text-ink group-hover:text-brand">{q.text}</p>
                        </Link>
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </>
          ) : (
            <>
              <CardHeader title={isNew ? "Start with these" : "Recommended practice"} subtitle="A mix of topics, easiest first. No assignments are due right now."
                icon={<Target className="size-[1.125rem]" />}
                action={<Link to="/app/practice" className="text-sm font-semibold text-brand hover:underline">All questions</Link>} />
              {picks.length === 0 ? (
                <p className="text-sm text-muted">{practice.loading ? "Loading questions…" : "No practice questions are available yet. Your teacher can open questions for practice."}</p>
              ) : (
                <ul className="grid grid-cols-1 gap-3 @2xl:grid-cols-2">
                  {picks.map((q) => (
                    <li key={q.id}>
                      <Link to={`/app/practice/${q.id}`} className="group flex h-full flex-col rounded-2xl border border-line p-4 transition hover:-translate-y-0.5 hover:border-brand/40 hover:bg-surface-2/50 hover:shadow-card">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge tone="brand">{q.topic}</Badge>
                          <Badge tone={DIFFICULTY[q.difficulty].tone}>{DIFFICULTY[q.difficulty].label}</Badge>
                        </div>
                        <p className="mt-3 flex-1 font-semibold leading-snug text-ink group-hover:text-brand">{q.text}</p>
                        <span className="mt-3 inline-flex items-center gap-1 text-sm font-semibold text-brand">Answer <ArrowRight className="size-4 transition group-hover:translate-x-0.5" /></span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </Card>

        {/* Trend, or topics to explore for new students */}
        <Card className="@5xl:col-span-2">
          {isNew ? (
            <>
              <CardHeader title="Topics to explore" subtitle="Interview areas in the question bank" icon={<BookOpen className="size-[1.125rem]" />} />
              <ul className="grid grid-cols-1 gap-1">
                {topicCounts.slice(0, 8).map(([topic, count]) => (
                  <li key={topic}>
                    <Link to={`/app/practice?topic=${encodeURIComponent(topic)}`} className="group flex items-center gap-3 rounded-xl px-3 py-2.5 transition hover:bg-surface-2">
                      <span className="size-2 shrink-0 rounded-full bg-brand" />
                      <span className="min-w-0 flex-1 font-medium text-ink-2 group-hover:text-brand">{topic}</span>
                      <span className="whitespace-nowrap text-sm text-muted">{plural(count, "question")}</span>
                      <ArrowRight className="size-4 shrink-0 text-muted transition group-hover:translate-x-0.5 group-hover:text-brand" />
                    </Link>
                  </li>
                ))}
                {topicCounts.length === 0 && <li className="text-sm text-muted">Topics appear here once questions are added.</li>}
              </ul>
            </>
          ) : (
            <>
              <CardHeader title="Score trend" subtitle="Your last 20 answers" icon={<Flame className="size-[1.125rem]" />} />
              <Sparkline values={p.recent.map((r) => r.percentage ?? 0)} />
              {p.topics.length > 0 && (
                <ul className="mt-5 space-y-3">
                  {p.topics.slice(0, 5).map((t) => (
                    <li key={t.topic}>
                      <div className="mb-1 flex justify-between text-sm"><span className="font-medium text-ink-2">{t.topic}</span><span className="font-semibold text-muted">{Math.round(t.average)}%</span></div>
                      <Meter value={t.average} max={100} label={`${t.topic} average`} />
                    </li>
                  ))}
                </ul>
              )}
              <Link to="/app/progress" className="mt-5 inline-flex items-center gap-1 text-sm font-semibold text-brand hover:underline">Full progress <ArrowRight className="size-3.5" /></Link>
            </>
          )}
        </Card>
      </div>

      {attempts.data?.attempts.length ? (
        <Card>
          <CardHeader title="Recent answers" icon={<History className="size-[1.125rem]" />}
            action={<Link to="/app/history" className="text-sm font-semibold text-brand hover:underline">All answers</Link>} />
          <AttemptList attempts={attempts.data.attempts} base="/app/attempts" />
        </Card>
      ) : (
        <Card>
          <CardHeader title="How your answers are graded" subtitle="Seven criteria, each scored 0–10. The weights show what matters most."
            icon={<Gauge className="size-[1.125rem]" />} />
          <ul className="grid grid-cols-1 gap-x-8 gap-y-5 @2xl:grid-cols-2 @5xl:grid-cols-4">
            {(rubric.data?.criteria ?? []).map((c) => (
              <li key={c.key}>
                <div className="mb-1.5 flex items-baseline justify-between gap-2">
                  <span className="font-semibold text-ink">{c.label}</span>
                  <span className="font-mono text-sm font-semibold text-brand">{c.default_weight}%</span>
                </div>
                <Meter value={c.default_weight} max={30} tone="brand" label={`${c.label} weight`} />
                <p className="mt-1.5 text-sm text-muted">{c.description}</p>
              </li>
            ))}
          </ul>
          <p className="mt-6 rounded-2xl bg-surface-2 px-4 py-3 text-sm text-muted">
            Wrong, off-topic or vague answers are capped and copied text is flagged — so a clear, correct answer with an example always beats a long one.
          </p>
        </Card>
      )}
    </div>
  );
}
