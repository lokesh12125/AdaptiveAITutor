import { Maximize2, X } from "lucide-react";
import { useState } from "react";
import { cx } from "../../lib/format";
import { setZoomFix, TEXT_SIZES, setTextSize, useUiScale } from "../../lib/uiScale";

const isMac = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
const DISMISS_KEY = "eg-zoom-notice-dismissed";

/** Shown only when the browser is zoomed out, which makes everything look tiny. */
export function ZoomNotice({ className }: { className?: string }) {
  const { zoom, zoomFix } = useUiScale();
  const [dismissed, setDismissed] = useState(() => {
    try { return sessionStorage.getItem(DISMISS_KEY) === "1"; } catch { return false; }
  });
  if (zoom >= 0.9 || zoomFix || dismissed) return null;
  const pct = Math.round(zoom * 10) * 10;
  return (
    <div role="status" className={cx("flex flex-col gap-3 rounded-2xl border border-info/25 bg-info-soft px-4 py-3 text-sm text-ink-2 @xl:flex-row @xl:items-center", className)}>
      <Maximize2 className="hidden size-5 shrink-0 text-info @xl:block" />
      <p className="flex-1">
        <b className="text-ink">Your browser is zoomed out (about {pct}%), so everything looks small.</b>{" "}
        Press <kbd className="rounded-md border border-line bg-surface px-1.5 py-0.5 font-mono text-xs">{isMac ? "⌘" : "Ctrl"} 0</kbd> to reset it, or let ExplainGrade fix the size for you.
      </p>
      <div className="flex shrink-0 items-center gap-2">
        <button onClick={() => setZoomFix(true)} className="h-9 rounded-xl bg-info px-4 text-sm font-semibold text-white shadow-card-sm hover:brightness-110 dark:text-[#0a0b14]">
          Fix size
        </button>
        <button onClick={() => { setDismissed(true); try { sessionStorage.setItem(DISMISS_KEY, "1"); } catch { /* ignore */ } }}
          className="grid size-9 place-items-center rounded-xl text-muted hover:bg-surface hover:text-ink" aria-label="Dismiss">
          <X className="size-4" />
        </button>
      </div>
    </div>
  );
}

/** Text-size picker (and the zoom fix when relevant) for the account menu and settings. */
export function TextSizeControl() {
  const { text, zoom, zoomFix } = useUiScale();
  return (
    <div className="space-y-2">
      <div role="radiogroup" aria-label="Text size" className="grid grid-cols-3 gap-1 rounded-xl bg-surface-2 p-1">
        {TEXT_SIZES.map((t, i) => (
          <button key={t.value} role="radio" aria-checked={text === t.value} onClick={() => setTextSize(t.value)}
            className={cx("flex h-9 items-center justify-center rounded-lg font-semibold transition",
              text === t.value ? "bg-surface text-ink shadow-card-sm" : "text-muted hover:text-ink")}
            title={t.label}>
            <span className={["text-xs", "text-sm", "text-base"][i]}>A</span><span className="sr-only">{t.label}</span>
          </button>
        ))}
      </div>
      {(zoom < 0.9 || zoomFix) && (
        <label className="flex items-center justify-between gap-3 rounded-lg px-1 text-xs text-muted">
          <span>Fix size for zoomed-out browser</span>
          <input type="checkbox" checked={zoomFix} onChange={(e) => setZoomFix(e.target.checked)} className="size-4 accent-[var(--brand)]" />
        </label>
      )}
    </div>
  );
}
