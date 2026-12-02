import {
  BookOpenCheck, BookText, ChevronRight, ClipboardList, FilePlus2, FileStack, FlaskConical, GraduationCap, History, LayoutDashboard,
  LibraryBig, LogOut, Menu, Moon, MoreHorizontal, Sun, Target, TrendingUp, UserCog, X, type LucideIcon,
} from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { isTeacher, useAuth } from "../../lib/auth";
import { cx } from "../../lib/format";
import { useApi } from "../../lib/hooks";
import { ThemeToggle, useTheme } from "../../lib/theme";
import { buttonClass } from "../ui/primitives";
import { ErrorBoundary } from "./ErrorBoundary";
import { TextSizeControl, ZoomNotice } from "./ZoomNotice";

interface NavItem { to: string; label: string; short?: string; icon: LucideIcon; end?: boolean; badge?: number }
interface NavGroup { label: string; items: NavItem[] }

const studentGroups: NavGroup[] = [
  { label: "Learn", items: [
    { to: "/app", label: "Dashboard", short: "Home", icon: LayoutDashboard, end: true },
    { to: "/app/assignments", label: "Assignments", icon: ClipboardList },
    { to: "/app/practice", label: "Practice", icon: Target },
  ] },
  { label: "Track", items: [
    { to: "/app/history", label: "My answers", short: "Answers", icon: History },
    { to: "/app/progress", label: "Progress", icon: TrendingUp },
  ] },
];

const teacherGroups = (pending: number): NavGroup[] => [
  { label: "Teach", items: [
    { to: "/teach", label: "Overview", icon: LayoutDashboard, end: true },
    { to: "/teach/questions", label: "Question bank", short: "Questions", icon: LibraryBig },
    { to: "/teach/assignments", label: "Assignments", icon: ClipboardList },
    { to: "/teach/review", label: "Review queue", short: "Review", icon: BookOpenCheck, badge: pending },
  ] },
  { label: "Tools", items: [
    { to: "/teach/playground", label: "Try the grader", short: "Grader", icon: FlaskConical },
    { to: "/teach/exams", label: "Exams & sheets", short: "Exams", icon: FileStack },
    { to: "/teach/documents", label: "Reference docs", short: "Docs", icon: BookText },
  ] },
];

/** Titles for the header breadcrumb; the first matching prefix wins. */
const titles: [string, string][] = [
  ["/teach/questions/new", "New question"], ["/teach/questions/", "Edit question"], ["/teach/questions", "Question bank"],
  ["/teach/assignments/new", "New assignment"], ["/teach/assignments/", "Assignment"], ["/teach/assignments", "Assignments"],
  ["/teach/attempts/", "Review answer"], ["/teach/review", "Review queue"], ["/teach/playground", "Try the grader"],
  ["/teach/exams/", "Exam"], ["/teach/exams", "Exams & sheets"], ["/teach/documents", "Reference documents"],
  ["/teach/account", "Account"], ["/teach", "Overview"],
  ["/app/assignments/", "Assignment"], ["/app/assignments", "Assignments"], ["/app/practice/", "Answer"],
  ["/app/practice", "Practice"], ["/app/history", "My answers"], ["/app/attempts/", "Result"], ["/app/progress", "Progress"],
  ["/app/account", "Account"], ["/app", "Dashboard"],
];
const pageTitle = (path: string) =>
  titles.find(([prefix]) => (prefix.endsWith("/") ? path.startsWith(prefix) : path === prefix))?.[1] ?? "";

export function Logo({ compact = false, className }: { compact?: boolean; className?: string }) {
  return (
    <span className={cx("flex items-center gap-2.5", className)}>
      <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-brand-gradient text-white shadow-[0_6px_16px_-6px_color-mix(in_oklab,var(--brand)_70%,transparent)]">
        <GraduationCap className="size-5" />
      </span>
      {!compact && (
        <span className="leading-tight">
          <span className="block whitespace-nowrap text-[1rem] font-extrabold tracking-tight text-ink">ExplainGrade</span>
          <span className="block whitespace-nowrap text-[0.75rem] font-semibold text-muted">AI placement prep</span>
        </span>
      )}
    </span>
  );
}

function initialsOf(name: string) {
  return name.split(/\s+/).map((p) => p[0]).join("").slice(0, 2).toUpperCase() || "?";
}

export function Avatar({ name, size = "md" }: { name: string; size?: "sm" | "md" }) {
  return (
    <span className={cx("grid shrink-0 place-items-center rounded-full bg-brand-gradient font-bold text-white", size === "sm" ? "size-8 text-[0.75rem]" : "size-9 text-xs")}>
      {initialsOf(name)}
    </span>
  );
}

/* ── Navigation pieces ─────────────────────────────────────── */

function NavLinkItem({ item, rail, onNavigate }: { item: NavItem; rail?: boolean; onNavigate?: () => void }) {
  const Icon = item.icon;
  return (
    <NavLink to={item.to} end={item.end} onClick={onNavigate} title={rail ? item.label : undefined}
      className={({ isActive }) => cx(
        "group relative flex items-center rounded-xl text-[0.9688rem] font-semibold transition",
        rail ? "size-12 justify-center" : "gap-3 px-3 py-2.5",
        isActive ? "bg-brand-soft text-brand" : "text-muted hover:bg-surface-2 hover:text-ink",
      )}>
      {({ isActive }) => (
        <>
          {isActive && !rail && <span aria-hidden className="absolute -left-4 top-2 bottom-2 w-1 rounded-r-full bg-brand" />}
          <Icon className="size-[1.1875rem] shrink-0" aria-hidden />
          {rail ? <span className="sr-only">{item.label}</span> : <span className="flex-1 truncate">{item.label}</span>}
          {!!item.badge && (
            <span className={cx("grid min-w-5 place-items-center rounded-full bg-warn px-1.5 text-[0.75rem] font-bold text-white",
              rail && "absolute -right-0.5 -top-0.5 h-5")}>{item.badge > 99 ? "99+" : item.badge}</span>
          )}
        </>
      )}
    </NavLink>
  );
}

function SidebarNav({ groups, area, rail, onNavigate }: { groups: NavGroup[]; area: "app" | "teach"; rail?: boolean; onNavigate?: () => void }) {
  return (
    <nav aria-label="Main" className={cx("flex flex-1 flex-col overflow-y-auto", rail ? "items-center gap-1.5" : "gap-6")}>
      {groups.map((group, i) => (
        <div key={group.label} className={cx(rail ? "flex flex-col items-center gap-1.5" : "space-y-1")}>
          {!rail && <p className="px-3 pb-1 text-[0.75rem] font-bold uppercase tracking-[0.14em] text-muted/80">{group.label}</p>}
          {rail && i > 0 && <span aria-hidden className="my-1.5 h-px w-8 bg-line" />}
          {group.items.map((item) => <NavLinkItem key={item.to} item={item} rail={rail} onNavigate={onNavigate} />)}
        </div>
      ))}
      <div className="mt-auto">
        <NavLinkItem item={{ to: `/${area}/account`, label: "Account", icon: UserCog }} rail={rail} onNavigate={onNavigate} />
      </div>
    </nav>
  );
}

function UserMenu() {
  const { user, logout, authEnabled } = useAuth();
  const { dark, toggle } = useTheme();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const area = isTeacher(user) ? "teach" : "app";

  useEffect(() => {
    if (!open) return;
    const onClick = (e: MouseEvent) => !ref.current?.contains(e.target as Node) && setOpen(false);
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  if (!user) return null;
  return (
    <div ref={ref} className="relative">
      <button onClick={() => setOpen((o) => !o)} aria-haspopup="menu" aria-expanded={open} aria-label="Account menu"
        className="flex items-center gap-2 rounded-full p-1 transition hover:bg-surface-2 sm:pr-3">
        <Avatar name={user.display_name} size="sm" />
        <span className="hidden max-w-36 truncate text-sm font-semibold text-ink sm:block">{user.display_name.split(" ")[0]}</span>
      </button>
      {open && (
        <div role="menu" className="card absolute right-0 top-12 z-50 w-72 overflow-hidden p-1.5 shadow-card-lg animate-fade-up">
          <div className="flex items-center gap-3 px-3 py-3">
            <Avatar name={user.display_name} />
            <div className="min-w-0">
              <p className="truncate text-sm font-bold text-ink">{user.display_name}</p>
              <p className="truncate text-xs capitalize text-muted">{user.anonymous ? "Auth disabled" : `${user.role} · @${user.username}`}</p>
            </div>
          </div>
          <div className="my-1 h-px bg-line" />
          <Link role="menuitem" to={`/${area}/account`} onClick={() => setOpen(false)} className="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-ink-2 hover:bg-surface-2">
            <UserCog className="size-4 text-muted" /> Account settings
          </Link>
          <div className="px-3 pb-2 pt-1.5">
            <p className="mb-2 text-xs font-semibold text-muted">Text size</p>
            <TextSizeControl />
          </div>
          <div className="my-1 h-px bg-line" />
          <button role="menuitem" onClick={toggle} className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-ink-2 hover:bg-surface-2">
            {dark ? <Sun className="size-4 text-muted" /> : <Moon className="size-4 text-muted" />} {dark ? "Light theme" : "Dark theme"}
          </button>
          {authEnabled && (
            <button role="menuitem" onClick={() => { logout(); navigate("/login"); }} className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-bad hover:bg-bad-soft">
              <LogOut className="size-4" /> Sign out
            </button>
          )}
        </div>
      )}
    </div>
  );
}

function BottomNav({ items, onMore }: { items: NavItem[]; onMore?: () => void }) {
  return (
    <nav aria-label="Quick navigation" className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-surface/90 pb-[env(safe-area-inset-bottom)] backdrop-blur-xl md:hidden">
      <ul className="mx-auto flex max-w-lg items-stretch justify-around px-1">
        {items.map(({ to, label, short, icon: Icon, end, badge }) => (
          <li key={to} className="flex-1">
            <NavLink to={to} end={end} className={({ isActive }) => cx("relative flex flex-col items-center gap-1 py-2.5 text-[0.75rem] font-semibold transition",
              isActive ? "text-brand" : "text-muted")}>
              {({ isActive }) => (
                <>
                  <span className={cx("grid h-7 w-12 place-items-center rounded-full transition", isActive && "bg-brand-soft")}><Icon className="size-[1.1875rem]" /></span>
                  {short ?? label}
                  {!!badge && <span className="absolute right-[22%] top-1.5 size-2 rounded-full bg-warn" />}
                </>
              )}
            </NavLink>
          </li>
        ))}
        {onMore && (
          <li className="flex-1">
            <button onClick={onMore} className="flex w-full flex-col items-center gap-1 py-2.5 text-[0.75rem] font-semibold text-muted">
              <span className="grid h-7 w-12 place-items-center"><MoreHorizontal className="size-[1.1875rem]" /></span>More
            </button>
          </li>
        )}
      </ul>
    </nav>
  );
}

/* ── Shell ─────────────────────────────────────────────────── */

export function AppShell({ area }: { area: "app" | "teach" }) {
  const [drawer, setDrawer] = useState(false);
  const location = useLocation();
  const { user } = useAuth();
  // Refreshed on each navigation so the review badge stays current.
  const queue = useApi<{ pending: number }>(area === "teach" ? `/api/review/queue?limit=1&v=${encodeURIComponent(location.pathname)}` : null);
  const groups = area === "app" ? studentGroups : teacherGroups(queue.data?.pending ?? 0);
  const flat = groups.flatMap((g) => g.items);
  const title = pageTitle(location.pathname);

  useEffect(() => {
    setDrawer(false);
    window.scrollTo(0, 0);
  }, [location.pathname]);

  const quick = area === "app"
    ? { to: "/app/practice", label: "Practise", icon: Target }
    : { to: "/teach/questions/new", label: "New question", icon: FilePlus2 };
  const QuickIcon = quick.icon;

  return (
    <div className="min-h-dvh bg-canvas">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[70] focus:rounded-lg focus:bg-brand focus:px-4 focus:py-2 focus:text-brand-ink">
        Skip to content
      </a>

      {/* Icon rail on tablets keeps the content wide. */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[4.75rem] flex-col items-center gap-6 border-r border-line bg-sidebar py-5 md:flex lg:hidden">
        <Link to={`/${area}`} aria-label="Home"><Logo compact /></Link>
        <SidebarNav groups={groups} area={area} rail />
      </aside>

      {/* Full sidebar from laptop width. */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[16.5rem] flex-col gap-7 border-r border-line bg-sidebar px-4 py-5 lg:flex">
        <Link to={`/${area}`} className="px-2"><Logo /></Link>
        <SidebarNav groups={groups} area={area} />
        <div className="rounded-2xl border border-line bg-surface-2/60 p-3.5">
          <p className="text-xs font-bold text-ink">{area === "app" ? "Tip for full marks" : "Grading you can trust"}</p>
          <p className="mt-1 text-xs leading-relaxed text-muted">
            {area === "app"
              ? "Cover every key point, use the right terms and add an example. Length alone earns nothing."
              : "Every score shows its rubric maths and quoted evidence. Override anything from the review queue."}
          </p>
        </div>
      </aside>

      {/* Drawer on phones (also opened by "More"). */}
      {drawer && (
        <div className="fixed inset-0 z-50 md:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
          <div className="absolute inset-0 bg-black/50 backdrop-blur-sm" onClick={() => setDrawer(false)} />
          <div className="absolute inset-y-0 left-0 flex w-[min(20rem,86vw)] flex-col gap-7 border-r border-line bg-sidebar px-4 py-5 animate-slide-in">
            <div className="flex items-center justify-between px-2">
              <Logo />
              <button onClick={() => setDrawer(false)} className="rounded-lg p-2 text-muted hover:bg-surface-2" aria-label="Close menu"><X className="size-5" /></button>
            </div>
            <SidebarNav groups={groups} area={area} onNavigate={() => setDrawer(false)} />
          </div>
        </div>
      )}

      <div className="md:pl-[4.75rem] lg:pl-[16.5rem]">
        <header className="sticky top-0 z-20 border-b border-line bg-canvas/80 backdrop-blur-xl">
          <div className="mx-auto flex h-16 w-full max-w-[120rem] items-center gap-2 px-4 sm:gap-3 sm:px-6 lg:px-8 2xl:px-12">
            <button onClick={() => setDrawer(true)} className="-ml-1 rounded-lg p-2 text-muted hover:bg-surface-2 md:hidden" aria-label="Open menu">
              <Menu className="size-5" />
            </button>
            <div className="hidden min-w-0 items-center gap-2 text-sm md:flex">
              <span className="font-medium text-muted">{area === "app" ? "Student" : "Teacher"}</span>
              <ChevronRight className="size-4 shrink-0 text-muted/60" />
              <span className="truncate font-bold text-ink">{title}</span>
            </div>
            <span className="truncate text-[1rem] font-bold text-ink md:hidden">{title}</span>
            <div className="flex-1" />
            <Link to={quick.to} className={buttonClass("soft", "sm", "max-sm:hidden")}>
              <QuickIcon className="size-4" /> {quick.label}
            </Link>
            <ThemeToggle />
            {user && <UserMenu />}
          </div>
        </header>
        <main id="main" className="@container mx-auto w-full max-w-[120rem] px-4 pb-28 pt-6 sm:px-6 sm:pt-8 md:pb-12 lg:px-8 2xl:px-12">
          <ZoomNotice className="mb-6" />
          <ErrorBoundary key={location.pathname} compact>
            <Outlet />
          </ErrorBoundary>
        </main>
      </div>

      <BottomNav items={area === "app" ? flat : flat.slice(0, 4)} onMore={area === "teach" ? () => setDrawer(true) : undefined} />
    </div>
  );
}

export function PublicShell({ children, nav = true }: { children: ReactNode; nav?: boolean }) {
  const { user } = useAuth();
  return (
    <div className="relative min-h-dvh overflow-x-clip bg-canvas">
      <div aria-hidden className="aurora pointer-events-none absolute inset-x-0 top-0 h-[44rem]" />
      <div aria-hidden className="grid-dots pointer-events-none absolute inset-x-0 top-0 h-[36rem] opacity-50 [mask-image:linear-gradient(to_bottom,black,transparent)]" />
      <header className="relative z-10 mx-auto flex w-full max-w-[90rem] items-center justify-between gap-4 px-4 py-4 sm:px-6 lg:px-8">
        <Link to="/"><Logo /></Link>
        <div className="flex items-center gap-2">
          {nav && !user && (
            <>
              <Link to="/login" className={buttonClass("ghost", "md", "max-sm:hidden")}>Sign in</Link>
              <Link to="/signup" className={buttonClass("primary", "md")}>Get started</Link>
            </>
          )}
          {nav && user && <Link to={isTeacher(user) ? "/teach" : "/app"} className={buttonClass("primary", "md")}>Open workspace</Link>}
          <ThemeToggle />
        </div>
      </header>
      <div className="@container relative z-10 mx-auto max-w-[90rem] px-4 sm:px-6 lg:px-8"><ZoomNotice className="mb-4" /></div>
      <div className="relative z-10">{children}</div>
    </div>
  );
}
