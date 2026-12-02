import {
  ArrowRight, BadgeCheck, CheckCircle2, CircleDashed, ClipboardCheck, Gauge, GraduationCap, Quote, ShieldCheck, Sparkles, Target,
  UserCheck, XCircle,
} from "lucide-react";
import { Link } from "react-router-dom";
import { PublicShell } from "../../components/layout/AppShell";
import { Meter, ScoreRing } from "../../components/ui/charts";
import { Badge, buttonClass } from "../../components/ui/primitives";
import { homeFor, useAuth } from "../../lib/auth";
import { useDocumentTitle } from "../../lib/hooks";

const features = [
  { icon: Gauge, title: "Seven-criterion rubric", text: "Correctness, completeness, depth, relevance, clarity, examples and originality — each scored 0–10 with a visible weight." },
  { icon: BadgeCheck, title: "Honest verdicts", text: "Correct, partial, incomplete, incorrect, irrelevant or generic. Wrong and off-topic answers are capped, so length never buys marks." },
  { icon: Quote, title: "Evidence, not vibes", text: "Every high score must quote the answer. Quotes are checked against the text; invented evidence earns nothing." },
  { icon: ShieldCheck, title: "Integrity built in", text: "Gibberish, copy-paste from the model answer, copying from classmates and prompt-injection attempts are caught." },
  { icon: UserCheck, title: "Teacher in the loop", text: "Unsure or flagged answers go to a review queue. Teachers override with a reason — and the grader learns from it." },
  { icon: Target, title: "Placement-ready topics", text: "OS, DBMS, OOP, DSA, networks, system design and HR, with a growing bank of real interview questions." },
];

const steps = [
  { icon: ClipboardCheck, title: "Teacher sets the question", text: "Add a reference answer and key points — or let the AI draft them for review." },
  { icon: Sparkles, title: "Student answers", text: "In their own words, from an assignment or self-practice. Drafts save as they type." },
  { icon: Gauge, title: "Instant, explained score", text: "Three independent gradings, a median per criterion, and exactly what was missing." },
];

const demoCriteria = [["Correctness", 9], ["Completeness", 7.5], ["Technical depth", 7], ["Examples", 8]] as const;
const demoPoints = [
  { label: "Mutual exclusion", status: "covered" }, { label: "Hold and wait", status: "covered" },
  { label: "No preemption", status: "covered" }, { label: "Circular wait", status: "covered" },
  { label: "A prevention strategy", status: "partial" },
] as const;

export default function Landing() {
  const { user } = useAuth();
  useDocumentTitle("");
  return (
    <PublicShell>
      {/* Hero */}
      <section className="grid-cols-1 mx-auto grid max-w-[90rem] items-center gap-14 px-4 pb-20 pt-8 sm:px-6 lg:grid-cols-[1.05fr_1fr] lg:gap-10 lg:px-8 lg:pb-28 lg:pt-14">
        <div className="animate-fade-up text-center lg:text-left">
          <span className="inline-flex items-center gap-2 rounded-full border border-line bg-surface/80 px-3.5 py-1.5 text-xs font-semibold text-ink-2 shadow-card-sm backdrop-blur">
            <span className="size-1.5 rounded-full bg-ok" /> AI answer evaluation for placement preparation
          </span>
          <h1 className="mt-6 text-[2.6rem] font-extrabold leading-[1.04] tracking-tight text-ink sm:text-6xl xl:text-7xl">
            Interview answers,<br /><span className="gradient-text">graded like an examiner.</span>
          </h1>
          <p className="mx-auto mt-6 max-w-xl text-lg leading-relaxed text-muted lg:mx-0 xl:text-xl">
            Write your answer, get a score you can trace criterion by criterion — plus the exact points you missed and how to fix them.
          </p>
          <div className="mt-9 flex flex-col justify-center gap-3 sm:flex-row lg:justify-start">
            {user ? (
              <Link to={homeFor(user)} className={buttonClass("primary", "lg")}>Open your workspace <ArrowRight className="size-4" /></Link>
            ) : (
              <>
                <Link to="/signup" className={buttonClass("primary", "lg")}>Start practising free <ArrowRight className="size-4" /></Link>
                <Link to="/login" className={buttonClass("secondary", "lg")}>Sign in</Link>
              </>
            )}
          </div>
          <dl className="mx-auto mt-12 grid max-w-lg grid-cols-3 gap-4 lg:mx-0">
            {[["7", "rubric criteria"], ["3×", "independent gradings"], ["100%", "evidence-checked"]].map(([value, label]) => (
              <div key={label} className="rounded-2xl border border-line bg-surface/70 px-3 py-4 text-center backdrop-blur">
                <dt className="sr-only">{label}</dt>
                <dd className="text-2xl font-extrabold tracking-tight text-ink sm:text-3xl">{value}</dd>
                <dd className="mt-0.5 text-xs font-medium text-muted">{label}</dd>
              </div>
            ))}
          </dl>
        </div>

        {/* Product preview */}
        <div className="relative mx-auto w-full max-w-xl animate-fade-up lg:max-w-none" style={{ animationDelay: "120ms" }} aria-label="Example evaluation (illustration)">
          <div aria-hidden className="absolute -inset-8 rounded-[3rem] bg-gradient-to-br from-brand/30 via-brand-2/20 to-accent/20 blur-3xl" />
          <div className="card relative p-6 pb-12 shadow-card-lg sm:p-7 sm:pb-14">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="brand">Operating Systems</Badge><Badge tone="warn">Medium</Badge>
              <span className="ml-auto text-xs font-medium text-muted">Example result</span>
            </div>
            <p className="mt-3 text-lg font-bold leading-snug text-ink">What is a deadlock? Explain the four necessary conditions.</p>
            <div className="mt-6 flex flex-col items-center gap-6 sm:flex-row">
              <ScoreRing percent={82} size={132} label="82%" sublabel="8.2 / 10 marks" />
              <div className="flex-1 space-y-3.5 self-stretch">
                {demoCriteria.map(([label, score]) => (
                  <div key={label}>
                    <div className="mb-1.5 flex justify-between text-sm"><span className="font-medium text-ink-2">{label}</span><span className="font-mono font-semibold text-muted">{score}/10</span></div>
                    <Meter value={score} />
                  </div>
                ))}
              </div>
            </div>
            <div className="mt-6 flex items-center gap-2 rounded-2xl bg-ok-soft px-4 py-3 text-sm text-ok">
              <BadgeCheck className="size-4 shrink-0" /> <span><b>Correct.</b> <span className="text-ink-2">Add a prevention strategy for full marks.</span></span>
            </div>
          </div>
          <div className="card relative -mt-9 ml-auto mr-4 hidden w-64 p-4 shadow-card-lg sm:block lg:mr-10">
            <p className="text-xs font-bold uppercase tracking-wider text-muted">Key points</p>
            <ul className="mt-2.5 space-y-2">
              {demoPoints.map((p) => (
                <li key={p.label} className="flex items-center gap-2 text-sm text-ink-2">
                  {p.status === "covered" ? <CheckCircle2 className="size-4 text-ok" /> : <CircleDashed className="size-4 text-warn" />} {p.label}
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      {/* Features */}
      <section className="border-y border-line bg-surface/60 py-20 backdrop-blur lg:py-28">
        <div className="mx-auto max-w-[90rem] px-4 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-2xl text-center">
            <p className="text-sm font-bold uppercase tracking-[0.14em] text-brand">Why it's different</p>
            <h2 className="mt-3 text-3xl font-extrabold tracking-tight text-ink sm:text-4xl">Accurate, fair and explainable</h2>
            <p className="mt-4 text-lg text-muted">Built to avoid the classic failure of AI graders: rewarding long, confident, keyword-stuffed answers.</p>
          </div>
          <div className="grid-cols-1 mt-14 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {features.map(({ icon: Icon, title, text }) => (
              <div key={title} className="card card-interactive p-6 sm:p-7">
                <span className="grid size-12 place-items-center rounded-2xl bg-brand-soft text-brand"><Icon className="size-6" /></span>
                <h3 className="mt-5 text-lg font-bold text-ink">{title}</h3>
                <p className="mt-2 leading-relaxed text-muted">{text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Verdicts strip */}
      <section className="mx-auto max-w-[90rem] px-4 py-20 sm:px-6 lg:px-8 lg:py-28">
        <div className="grid grid-cols-1 items-center gap-12 lg:grid-cols-2">
          <div>
            <p className="text-sm font-bold uppercase tracking-[0.14em] text-brand">No free marks</p>
            <h2 className="mt-3 text-3xl font-extrabold tracking-tight text-ink sm:text-4xl">Every answer gets an honest verdict</h2>
            <p className="mt-4 text-lg leading-relaxed text-muted">
              The verdict comes from clear rules on the rubric scores, and some verdicts cap the total — so a wrong answer stays wrong,
              however well it is written.
            </p>
          </div>
          <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {[
              { label: "Correct", hint: "Right and complete", tone: "ok" as const, icon: CheckCircle2 },
              { label: "Partially correct", hint: "Some key points missing", tone: "info" as const, icon: CircleDashed },
              { label: "Incorrect", hint: "Capped at 30%", tone: "bad" as const, icon: XCircle },
              { label: "Irrelevant", hint: "Capped at 10%", tone: "bad" as const, icon: XCircle },
              { label: "Generic / vague", hint: "Capped at 40%", tone: "warn" as const, icon: CircleDashed },
              { label: "Copied", hint: "Flagged for the teacher", tone: "bad" as const, icon: ShieldCheck },
            ].map(({ label, hint, tone, icon: Icon }) => (
              <li key={label} className="card flex items-center gap-3 p-4">
                <span className={`grid size-10 shrink-0 place-items-center rounded-xl ${tone === "ok" ? "bg-ok-soft text-ok" : tone === "info" ? "bg-info-soft text-info" : tone === "warn" ? "bg-warn-soft text-warn" : "bg-bad-soft text-bad"}`}>
                  <Icon className="size-5" />
                </span>
                <span><span className="block font-bold text-ink">{label}</span><span className="text-sm text-muted">{hint}</span></span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {/* How it works */}
      <section className="border-t border-line bg-surface/60 py-20 lg:py-28">
        <div className="mx-auto max-w-[90rem] px-4 sm:px-6 lg:px-8">
          <h2 className="text-center text-3xl font-extrabold tracking-tight text-ink sm:text-4xl">How it works</h2>
          <ol className="grid-cols-1 relative mt-14 grid gap-5 md:grid-cols-3">
            <span aria-hidden className="absolute left-[16%] right-[16%] top-11 hidden h-px bg-gradient-to-r from-brand/0 via-brand/40 to-brand/0 md:block" />
            {steps.map(({ icon: Icon, title, text }, i) => (
              <li key={title} className="card relative p-7 text-center">
                <span className="relative mx-auto grid size-14 place-items-center rounded-2xl bg-brand-gradient text-white shadow-card"><Icon className="size-6" /></span>
                <span className="mt-4 block font-mono text-xs font-semibold text-brand">STEP 0{i + 1}</span>
                <h3 className="mt-1 text-lg font-bold text-ink">{title}</h3>
                <p className="mt-2 text-muted">{text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* CTA */}
      <section className="mx-auto max-w-[90rem] px-4 py-20 sm:px-6 lg:px-8">
        <div className="relative overflow-hidden rounded-[1.75rem] bg-brand-gradient px-6 py-14 text-center text-white shadow-card-lg sm:px-12">
          <div aria-hidden className="grid-dots absolute inset-0 opacity-20" />
          <GraduationCap className="relative mx-auto size-10 opacity-90" />
          <h2 className="relative mt-4 text-3xl font-extrabold tracking-tight sm:text-4xl">Your next interview answer can be better.</h2>
          <p className="relative mx-auto mt-3 max-w-xl text-white/80">Practise with real placement questions and see exactly what an examiner looks for.</p>
          <div className="relative mt-8 flex flex-col justify-center gap-3 sm:flex-row">
            <Link to={user ? homeFor(user) : "/signup"} className="inline-flex h-12 items-center justify-center gap-2 rounded-xl bg-white px-6 text-[1rem] font-bold text-[#3b2fc9] shadow-card hover:bg-white/90">
              {user ? "Open your workspace" : "Create a free account"} <ArrowRight className="size-4" />
            </Link>
          </div>
        </div>
      </section>

      <footer className="border-t border-line py-10">
        <div className="mx-auto flex max-w-[90rem] flex-col items-center justify-between gap-4 px-4 text-sm text-muted sm:flex-row sm:px-6 lg:px-8">
          <span className="flex items-center gap-2"><GraduationCap className="size-4 text-brand" /> ExplainGrade · AI answer evaluation for placement preparation</span>
          <span>Teachers: ask your administrator for an account.</span>
        </div>
      </footer>
    </PublicShell>
  );
}
