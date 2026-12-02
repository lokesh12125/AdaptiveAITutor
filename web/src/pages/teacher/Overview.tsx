import { BookOpenCheck, Check, ClipboardList, Copy, FilePlus2, Gauge, KeyRound, LayoutDashboard, LibraryBig, Rocket, ShieldAlert, ShieldCheck, Users } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { AttemptList } from "../../components/evaluation/AttemptList";
import { Meter, StackedBar } from "../../components/ui/charts";
import { Alert, Card, CardHeader, EmptyState, ErrorState, LinkButton, PageHeader, PageSkeleton, Stat } from "../../components/ui/primitives";
import { useAuth } from "../../lib/auth";
import { plural } from "../../lib/format";
import { useApi, useDocumentTitle } from "../../lib/hooks";
import type { AttemptListItem, TeacherOverview } from "../../lib/types";
import { verdictParts } from "../student/Progress";

export default function Overview() {
  useDocumentTitle("Overview");
  const overview = useApi<TeacherOverview>("/api/teacher/overview");
  const recent = useApi<{ attempts: AttemptListItem[] }>("/api/attempts?limit=8");
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const health = useApi<{ llm_providers: string[]; rule_based_fallback: boolean }>("/health");
  const security = useApi<SecurityReport>(isAdmin ? "/api/admin/security-check" : null);

  if (overview.loading) return <PageSkeleton />;
  if (overview.error || !overview.data) return <ErrorState message={overview.error ?? "No data"} onRetry={overview.reload} />;
  const o = overview.data;

  return (
    <>
      <PageHeader icon={<LayoutDashboard />} eyebrow="Teacher workspace" title="Overview" subtitle="How your class is doing, and what needs your attention."
        actions={<>
          <LinkButton to="/teach/questions/new" variant="secondary" icon={<FilePlus2 className="size-4" />}>New question</LinkButton>
          <LinkButton to="/teach/assignments/new" icon={<ClipboardList className="size-4" />}>New assignment</LinkButton>
        </>} />

      {security.data && <SecurityPanel report={security.data} />}

      {!isAdmin && health.data && health.data.llm_providers.length === 0 && (
        <Alert tone="warn" className="mb-6" title="AI grading is not configured">
          No LLM API key is set on the server, so answers cannot be graded{health.data.rule_based_fallback ? " (an offline keyword estimate is enabled instead)" : ""}.
          Add <code className="font-mono">GEMINI_API_KEY</code> (or OpenAI/Anthropic) to <code className="font-mono">.env</code> and restart the API.
        </Alert>
      )}

      <div className="grid grid-cols-2 gap-3 sm:gap-4 @5xl:grid-cols-4">
        <Stat label="Students" value={o.students} icon={<Users className="size-4" />} hint={`${o.attempts} answer${o.attempts === 1 ? "" : "s"} graded in total`} />
        <Stat label="Class average" value={o.average_percentage === null ? "—" : `${Math.round(o.average_percentage)}%`} icon={<Gauge className="size-4" />} tone="info"
          hint={`${o.attempts_today} answer${o.attempts_today === 1 ? "" : "s"} today`} />
        <Stat label="Question bank" value={o.questions} icon={<LibraryBig className="size-4" />} tone="ok" hint={`${o.published} of ${o.assignments} assignments published`} />
        <Link to="/teach/review" className="block">
          <Stat label="Awaiting review" value={o.pending_reviews} icon={<BookOpenCheck className="size-4" />} tone={o.pending_reviews ? "warn" : "ok"}
            hint={o.pending_reviews ? "Open the review queue →" : "Nothing flagged"} />
        </Link>
      </div>

      {o.attempts === 0 ? (
        <GettingStarted questions={o.questions} published={o.published} students={o.students} aiReady={!!health.data?.llm_providers.length} />
      ) : (
      <>
      <div className="grid-cols-1 mt-6 grid gap-6 @4xl:grid-cols-2">
        <Card>
          <CardHeader title="Topic performance" subtitle="Average score per topic, weakest first" />
          {o.topics.length ? (
            <ul className="space-y-4">
              {o.topics.map((t) => (
                <li key={t.topic}>
                  <div className="mb-1.5 flex justify-between text-sm"><span className="font-medium text-ink">{t.topic}</span>
                    <span className="text-muted"><b className="text-ink">{Math.round(t.average)}%</b> · {plural(t.answers, "answer")}</span></div>
                  <Meter value={t.average} max={100} label={`${t.topic} average`} />
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-muted">No graded answers yet.</p>}
        </Card>
        <Card>
          <CardHeader title="Verdict mix" subtitle="How answers were classified" />
          <StackedBar parts={verdictParts(o.verdicts)} />
        </Card>
      </div>

      <Card className="mt-6">
        <CardHeader title="Latest answers" />
        {recent.data?.attempts.length ? <AttemptList attempts={recent.data.attempts} base="/teach/attempts" showStudent /> : (
          <EmptyState icon={<ClipboardList className="size-5" />} title="No answers yet" action={<LinkButton to="/teach/assignments/new">Publish an assignment</LinkButton>}>
            Student answers appear here as soon as they are graded.
          </EmptyState>
        )}
      </Card>
      </>
      )}
    </>
  );
}

interface SecurityReport { ok: boolean; issues: { level: "critical" | "warning" | "info"; message: string; fix: string }[] }

/** Admin-only deployment self-check: what to fix before (or while) running live. */
function SecurityPanel({ report }: { report: SecurityReport }) {
  const serious = report.issues.filter((i) => i.level !== "info");
  if (!serious.length) {
    return (
      <Alert tone="ok" className="mb-6" title="Deployment check passed">
        <span className="inline-flex items-center gap-1.5"><ShieldCheck className="size-4" />No security or configuration problems found.</span>
      </Alert>
    );
  }
  const critical = serious.some((i) => i.level === "critical");
  return (
    <Alert tone={critical ? "bad" : "warn"} className="mb-6" title={critical ? "Fix before going live" : "Deployment check: warnings"}>
      <ul className="mt-1 space-y-2">
        {serious.map((i) => (
          <li key={i.message} className="flex gap-2">
            <ShieldAlert className="mt-0.5 size-4 shrink-0" />
            <span><b className="font-semibold">{i.message}</b> <span className="opacity-80">{i.fix}</span></span>
          </li>
        ))}
      </ul>
    </Alert>
  );
}

/** First-run checklist for a new teacher; each step ticks itself off. */
function GettingStarted({ questions, published, students, aiReady }: { questions: number; published: number; students: number; aiReady: boolean }) {
  const [copied, setCopied] = useState(false);
  const signupUrl = `${window.location.origin}/signup`;
  const steps = [
    { done: aiReady, icon: KeyRound, title: "Add an AI key", text: "Grading needs an LLM key (GEMINI_API_KEY in .env), then restart the API.", action: null },
    { done: questions > 0, icon: LibraryBig, title: "Prepare questions", text: `${plural(questions, "question")} in the bank. Add your own or edit the answer keys.`, action: <LinkButton to="/teach/questions" variant="secondary" size="sm">Open bank</LinkButton> },
    { done: published > 0, icon: ClipboardList, title: "Publish an assignment", text: "Pick questions, set a due date and publish.", action: <LinkButton to="/teach/assignments/new" size="sm">New assignment</LinkButton> },
    { done: students > 0, icon: Users, title: "Invite students", text: "Share the sign-up link. Students create their own accounts.", action: (
      <button onClick={async () => { try { await navigator.clipboard.writeText(signupUrl); setCopied(true); setTimeout(() => setCopied(false), 2000); } catch { /* clipboard blocked */ } }}
        className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-line bg-surface px-3 text-[0.875rem] font-semibold text-ink shadow-card-sm hover:bg-surface-2">
        {copied ? <Check className="size-4 text-ok" /> : <Copy className="size-4" />} {copied ? "Copied" : "Copy link"}
      </button>
    ) },
  ];
  const done = steps.filter((s) => s.done).length;
  return (
    <Card className="mt-6">
      <CardHeader title="Get your class started" subtitle={`${done} of ${steps.length} done — class insights appear here once students start answering.`} icon={<Rocket className="size-[1.125rem]" />} />
      <div className="mb-6 h-2 overflow-hidden rounded-full bg-surface-3"><div className="h-full rounded-full bg-brand-gradient transition-[width]" style={{ width: `${(done / steps.length) * 100}%` }} /></div>
      <ol className="grid grid-cols-1 gap-4 @3xl:grid-cols-2 @6xl:grid-cols-4">
        {steps.map(({ done: isDone, icon: Icon, title, text, action }, i) => (
          <li key={title} className={`flex flex-col rounded-2xl border p-5 ${isDone ? "border-ok/30 bg-ok-soft/50" : "border-line bg-surface-2/40"}`}>
            <div className="flex items-center justify-between">
              <span className={`grid size-11 place-items-center rounded-2xl ${isDone ? "bg-ok-fill text-white" : "bg-brand-soft text-brand"}`}>{isDone ? <Check className="size-5" /> : <Icon className="size-5" />}</span>
              <span className="font-mono text-xs font-semibold text-muted">STEP {i + 1}</span>
            </div>
            <p className="mt-4 font-bold text-ink">{title}</p>
            <p className="mt-1 flex-1 text-sm text-muted">{text}</p>
            {action && !isDone && <div className="mt-4">{action}</div>}
            {i === 3 && <p className="mt-3 truncate rounded-lg bg-surface px-2.5 py-1.5 font-mono text-xs text-muted" title={signupUrl}>{signupUrl}</p>}
          </li>
        ))}
      </ol>
    </Card>
  );
}
