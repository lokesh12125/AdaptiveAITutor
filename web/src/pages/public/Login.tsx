import { ArrowRight, BadgeCheck, Eye, EyeOff, Gauge, Quote } from "lucide-react";
import { useState, type ChangeEvent, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Logo } from "../../components/layout/AppShell";
import { ScoreRing } from "../../components/ui/charts";
import { Field, Input } from "../../components/ui/form";
import { Alert, Button } from "../../components/ui/primitives";
import { homeFor, useAuth } from "../../lib/auth";
import { useDocumentTitle } from "../../lib/hooks";
import { ThemeToggle } from "../../lib/theme";
import { ZoomNotice } from "../../components/layout/ZoomNotice";

const points = [
  { icon: Gauge, title: "A score you can trace", text: "Seven weighted criteria, with the maths shown." },
  { icon: Quote, title: "Feedback with evidence", text: "See which of your sentences earned the marks." },
  { icon: BadgeCheck, title: "Know what to fix", text: "Missing key points and a model answer to compare." },
];

export default function Login({ mode }: { mode: "login" | "signup" }) {
  const signup = mode === "signup";
  useDocumentTitle(signup ? "Create account" : "Sign in");
  const auth = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from;
  const [form, setForm] = useState({ username: "", display_name: "", email: "", password: "" });
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const set = (key: keyof typeof form) => (e: ChangeEvent<HTMLInputElement>) => setForm((f) => ({ ...f, [key]: e.target.value }));

  async function submit(e: FormEvent) {
    e.preventDefault();
    setPending(true);
    setError(null);
    try {
      const user = signup
        ? await auth.signup({ username: form.username.trim(), display_name: form.display_name.trim(), password: form.password, email: form.email.trim() || undefined })
        : await auth.login(form.username.trim(), form.password);
      navigate(from && !from.startsWith("/login") ? from : homeFor(user), { replace: true });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="grid grid-cols-1 min-h-dvh bg-canvas lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
      {/* Brand panel (laptop and up) */}
      <aside className="relative hidden overflow-hidden bg-brand-gradient p-10 text-white lg:flex lg:flex-col xl:p-14">
        <div aria-hidden className="grid-dots absolute inset-0 opacity-20" />
        <div aria-hidden className="absolute -right-24 -top-24 size-96 rounded-full bg-white/10 blur-3xl" />
        <Link to="/" className="relative flex items-center gap-2.5 text-white">
          <span className="grid size-9 place-items-center rounded-xl bg-white/15 ring-1 ring-white/25"><Gauge className="size-5" /></span>
          <span className="text-[1rem] font-extrabold tracking-tight">ExplainGrade</span>
        </Link>
        <div className="relative my-auto max-w-lg py-12">
          <h2 className="text-4xl font-extrabold leading-tight tracking-tight xl:text-5xl">Practise answers. Get graded like an examiner.</h2>
          <ul className="mt-10 space-y-6">
            {points.map(({ icon: Icon, title, text }) => (
              <li key={title} className="flex gap-4">
                <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-white/15 ring-1 ring-white/20"><Icon className="size-5" /></span>
                <span><span className="block font-bold">{title}</span><span className="text-white/75">{text}</span></span>
              </li>
            ))}
          </ul>
          <div className="mt-12 flex items-center gap-5 rounded-3xl bg-white/10 p-5 ring-1 ring-white/20 backdrop-blur">
            <div className="rounded-full bg-white p-1.5 text-[#0e1122] [&_div]:!text-[#0e1122]"><ScoreRing percent={82} size={84} label="82%" /></div>
            <div>
              <p className="font-bold">Deadlocks · Operating Systems</p>
              <p className="mt-0.5 text-sm text-white/75">Correct — all four conditions explained. Add a prevention strategy for full marks.</p>
            </div>
          </div>
        </div>
        <p className="relative text-sm text-white/70">Teachers: ask your administrator for an account.</p>
      </aside>

      {/* Form */}
      <main className="relative flex flex-col">
        <div aria-hidden className="aurora pointer-events-none absolute inset-0 lg:hidden" />
        <div className="relative flex items-center justify-between p-4 sm:p-6">
          <Link to="/" className="lg:invisible"><Logo /></Link>
          <ThemeToggle />
        </div>
        <div className="relative flex flex-1 items-center justify-center px-4 pb-16 sm:px-6">
          <div className="@container w-full max-w-[26rem] animate-fade-up">
            <ZoomNotice className="mb-6" />
            <h1 className="text-3xl font-extrabold tracking-tight text-ink">{signup ? "Create your account" : "Welcome back"}</h1>
            <p className="mt-2 text-muted">
              {signup ? "Free for students. Start practising in under a minute." : "Sign in to continue to your workspace."}
            </p>
            {auth.sessionExpired && !signup && <Alert tone="info" className="mt-6">Your session has expired. Please sign in again.</Alert>}
            {!auth.authEnabled && (
              <Alert tone="info" className="mt-6">Authentication is disabled on this server. <Link className="font-semibold underline" to="/teach">Continue</Link></Alert>
            )}
            <form onSubmit={submit} className="mt-8 space-y-5" noValidate>
              {signup && (
                <Field label="Full name" htmlFor="display_name">
                  <Input id="display_name" autoComplete="name" required value={form.display_name} onChange={set("display_name")} placeholder="Asha Rao" />
                </Field>
              )}
              <Field label="Username" htmlFor="username" hint={signup ? "Letters, numbers and . _ @ - (3+ characters)." : undefined}>
                <Input id="username" autoComplete="username" required value={form.username} onChange={set("username")} autoFocus />
              </Field>
              {signup && (
                <Field label="Email" htmlFor="email" optional>
                  <Input id="email" type="email" autoComplete="email" value={form.email} onChange={set("email")} placeholder="you@college.edu" />
                </Field>
              )}
              <Field label="Password" htmlFor="password" hint={signup ? "At least 10 characters; avoid common passwords." : undefined}>
                <div className="relative">
                  <Input id="password" type={showPassword ? "text" : "password"} autoComplete={signup ? "new-password" : "current-password"} required
                    value={form.password} onChange={set("password")} className="pr-11" />
                  <button type="button" onClick={() => setShowPassword((s) => !s)} aria-label={showPassword ? "Hide password" : "Show password"}
                    className="absolute right-1.5 top-1/2 grid size-8 -translate-y-1/2 place-items-center rounded-lg text-muted hover:bg-surface-2 hover:text-ink">
                    {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                  </button>
                </div>
              </Field>
              {error && <Alert tone="bad">{error}</Alert>}
              <Button type="submit" size="lg" className="w-full" loading={pending}
                disabled={!form.username || !form.password || (signup && !form.display_name)}>
                {signup ? "Create account" : "Sign in"} {!pending && <ArrowRight className="size-4" />}
              </Button>
            </form>
            <p className="mt-8 text-center text-sm text-muted">
              {signup ? <>Already have an account? <Link to="/login" className="font-semibold text-brand hover:underline">Sign in</Link></>
                : <>New here? <Link to="/signup" className="font-semibold text-brand hover:underline">Create a student account</Link></>}
            </p>
          </div>
        </div>
      </main>
    </div>
  );
}
