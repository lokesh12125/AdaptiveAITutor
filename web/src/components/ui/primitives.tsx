import { AlertTriangle, CheckCircle2, Info, Loader2, XCircle } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Link } from "react-router-dom";
import { cx, toneSoft, type Tone } from "../../lib/format";

type Variant = "primary" | "secondary" | "ghost" | "danger" | "soft";
type Size = "sm" | "md" | "lg";

const variants: Record<Variant, string> = {
  primary: "bg-brand-gradient text-white shadow-[0_6px_16px_-6px_color-mix(in_oklab,var(--brand)_60%,transparent)] hover:brightness-110",
  secondary: "border border-line bg-surface text-ink shadow-card-sm hover:border-line-strong hover:bg-surface-2",
  soft: "bg-brand-soft text-brand hover:bg-brand/15",
  ghost: "text-muted hover:bg-surface-2 hover:text-ink",
  danger: "bg-bad text-white shadow-card-sm hover:brightness-110",
};
const sizes: Record<Size, string> = {
  sm: "h-9 px-3 text-[0.875rem] gap-1.5",
  md: "h-10 px-4 text-sm gap-2",
  lg: "h-12 px-6 text-[1rem] gap-2",
};

export function buttonClass(variant: Variant = "primary", size: Size = "md", extra = "") {
  return cx(
    "inline-flex shrink-0 items-center justify-center whitespace-nowrap rounded-xl font-semibold transition duration-150 active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50",
    variants[variant],
    sizes[size],
    extra,
  );
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
  icon?: ReactNode;
}

export function Button({ variant = "primary", size = "md", loading, icon, children, className, disabled, ...rest }: ButtonProps) {
  return (
    <button className={buttonClass(variant, size, cx(!children && "aspect-square px-0", className))} disabled={disabled || loading} aria-busy={loading} {...rest}>
      {loading ? <Loader2 className="size-4 animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  );
}

export function LinkButton({ to, variant = "primary", size = "md", icon, children, className }: {
  to: string; variant?: Variant; size?: Size; icon?: ReactNode; children: ReactNode; className?: string;
}) {
  return (
    <Link to={to} className={buttonClass(variant, size, className)}>
      {icon}
      {children}
    </Link>
  );
}

export function Card({ children, className, padded = true, interactive = false }: { children: ReactNode; className?: string; padded?: boolean; interactive?: boolean }) {
  return <div className={cx("card", interactive && "card-interactive", padded && "p-5 sm:p-6", className)}>{children}</div>;
}

export function CardHeader({ title, subtitle, action, icon }: { title: ReactNode; subtitle?: ReactNode; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="mb-5 flex items-start justify-between gap-3">
      <div className="flex min-w-0 items-start gap-3">
        {icon && <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-brand-soft text-brand">{icon}</span>}
        <div className="min-w-0">
          <h2 className="text-[1.125rem] font-bold text-ink">{title}</h2>
          {subtitle && <p className="mt-0.5 text-sm text-muted">{subtitle}</p>}
        </div>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}

export function Badge({ tone = "neutral", children, className, title }: { tone?: Tone; children: ReactNode; className?: string; title?: string }) {
  return (
    <span title={title} className={cx("inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold", toneSoft[tone], className)}>
      {children}
    </span>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <span role="status" className="inline-flex items-center gap-2 text-sm text-muted">
      <Loader2 className="size-4 animate-spin" aria-hidden />
      {label}
    </span>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cx("skeleton rounded-xl", className)} aria-hidden />;
}

export function PageSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading">
      <div className="space-y-2">
        <Skeleton className="h-4 w-32" />
        <Skeleton className="h-9 w-72 max-w-full" />
      </div>
      <div className="grid grid-cols-1 gap-4 @lg:grid-cols-2 @4xl:grid-cols-4">
        {[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-28 rounded-[1.25rem]" />)}
      </div>
      <Skeleton className="h-72 rounded-[1.25rem]" />
    </div>
  );
}

/** Friendly empty state with a soft illustration. */
export function EmptyState({ icon, title, children, action }: { icon?: ReactNode; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="relative flex flex-col items-center justify-center overflow-hidden rounded-[1.25rem] border border-dashed border-line-strong/70 bg-surface/50 px-6 py-14 text-center sm:py-16">
      <div aria-hidden className="grid-dots pointer-events-none absolute inset-0 opacity-60 [mask-image:radial-gradient(closest-side,black,transparent)]" />
      {icon && (
        <div className="relative mb-5">
          <div className="absolute inset-0 -m-3 rounded-full bg-brand/10 blur-xl" />
          <div className="relative grid size-16 place-items-center rounded-2xl border border-line bg-surface text-brand shadow-card [&>svg]:size-7">{icon}</div>
        </div>
      )}
      <h3 className="relative text-lg font-bold text-ink">{title}</h3>
      {children && <p className="relative mt-1.5 max-w-md text-[1rem] text-muted">{children}</p>}
      {action && <div className="relative mt-6">{action}</div>}
    </div>
  );
}

const alertIcons = { ok: CheckCircle2, warn: AlertTriangle, bad: XCircle, info: Info, brand: Info, neutral: Info };

export function Alert({ tone = "info", title, children, className }: { tone?: Tone; title?: string; children?: ReactNode; className?: string }) {
  const Icon = alertIcons[tone];
  return (
    <div role={tone === "bad" ? "alert" : "status"} className={cx("flex gap-3 rounded-2xl border border-current/15 px-4 py-3.5 text-sm", toneSoft[tone], className)}>
      <Icon className="mt-0.5 size-[1.125rem] shrink-0" aria-hidden />
      <div className="min-w-0 [overflow-wrap:anywhere]">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={cx("text-ink-2", title && "mt-0.5")}>{children}</div>}
      </div>
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <Alert tone="bad" title="Something went wrong">
      <p>{message}</p>
      {onRetry && (
        <button onClick={onRetry} className="mt-2 font-semibold underline underline-offset-2">
          Try again
        </button>
      )}
    </Alert>
  );
}

/** Key number with an icon tile; stays readable from phone width up. */
export function Stat({ label, value, hint, icon, tone = "brand" }: { label: string; value: ReactNode; hint?: ReactNode; icon?: ReactNode; tone?: Tone }) {
  return (
    <div className="card flex h-full items-start gap-4 p-4 animate-fade-up sm:p-5">
      {icon && <span className={cx("hidden size-11 shrink-0 place-items-center rounded-2xl @md:grid [&>svg]:size-5", toneSoft[tone])}>{icon}</span>}
      <div className="min-w-0 flex-1">
        <p className="truncate text-[0.75rem] font-bold uppercase tracking-wider text-muted sm:text-[0.8125rem]">{label}</p>
        <div className="mt-1 truncate text-2xl font-extrabold leading-tight tracking-tight text-ink sm:text-[1.75rem]">{value}</div>
        {hint && <p className="mt-0.5 line-clamp-2 text-xs text-muted sm:text-[0.875rem]">{hint}</p>}
      </div>
    </div>
  );
}

export function PageHeader({ title, subtitle, actions, eyebrow, icon }: { title: string; subtitle?: ReactNode; actions?: ReactNode; eyebrow?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="mb-7 flex flex-col gap-4 @3xl:flex-row @3xl:items-end @3xl:justify-between">
      <div className="flex min-w-0 items-start gap-4">
        {icon && <span className="hidden size-12 shrink-0 place-items-center rounded-2xl bg-brand-gradient text-white shadow-[0_8px_20px_-8px_color-mix(in_oklab,var(--brand)_60%,transparent)] sm:grid [&>svg]:size-6">{icon}</span>}
        <div className="min-w-0">
          {eyebrow && <div className="mb-1 text-xs font-bold uppercase tracking-[0.12em] text-brand">{eyebrow}</div>}
          <h1 className="text-[1.625rem] font-extrabold leading-tight tracking-tight text-ink sm:text-3xl">{title}</h1>
          {subtitle && <p className="mt-1.5 max-w-3xl text-[1rem] text-muted">{subtitle}</p>}
        </div>
      </div>
      {actions && <div className="flex flex-wrap gap-2 [&>*]:flex-1 @md:[&>*]:flex-none">{actions}</div>}
    </div>
  );
}

/** A labelled group of filters/controls that wraps neatly on small screens. */
export function Toolbar({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cx("card mb-6 flex flex-col gap-3 p-3 sm:p-4 @3xl:flex-row @3xl:flex-wrap @3xl:items-center", className)}>{children}</div>;
}
