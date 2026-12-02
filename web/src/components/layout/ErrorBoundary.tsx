import { AlertTriangle, RotateCcw } from "lucide-react";
import { Component, type ErrorInfo, type ReactNode } from "react";

interface State { error: Error | null }

/** Catches rendering errors so one broken view never blanks the whole app. */
export class ErrorBoundary extends Component<{ children: ReactNode; compact?: boolean }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("View crashed:", error, info.componentStack);
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    // A new deployment replaces hashed chunk files; a stale tab then fails to load a page.
    const staleBuild = /dynamically imported module|Importing a module script failed|Failed to fetch/i.test(error.message);
    return (
      <div className={this.props.compact ? "py-16" : "grid min-h-dvh place-items-center bg-canvas px-4"} role="alert">
        <div className="mx-auto max-w-md text-center">
          <span className="mx-auto grid size-12 place-items-center rounded-2xl bg-bad-soft text-bad"><AlertTriangle className="size-6" /></span>
          <h1 className="mt-4 text-xl font-bold text-ink">{staleBuild ? "A new version is available" : "This page hit a problem"}</h1>
          <p className="mt-2 text-sm text-muted">
            {staleBuild ? "The app was updated while this tab was open. Reload to continue." : "Your work on other pages is safe. Reloading usually fixes it; if not, tell your teacher or administrator."}
          </p>
          <button onClick={() => window.location.reload()}
            className="mt-5 inline-flex h-10 items-center gap-2 rounded-xl bg-brand px-4 text-sm font-semibold text-brand-ink hover:brightness-110">
            <RotateCcw className="size-4" /> Reload
          </button>
        </div>
      </div>
    );
  }
}
