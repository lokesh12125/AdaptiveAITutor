// UI scale: the user's text-size choice, plus an optional fix for a zoomed-out
// browser. The result is the CSS variable --ui-scale, which multiplies the root
// font size; since every size is in rem, the whole interface scales with it.
// public/theme-init.js applies the same calculation before first paint.
import { useSyncExternalStore } from "react";

export type TextSize = "default" | "large" | "larger";
export const TEXT_SIZES: { value: TextSize; label: string; factor: number }[] = [
  { value: "default", label: "Default", factor: 1 },
  { value: "large", label: "Large", factor: 1.12 },
  { value: "larger", label: "Larger", factor: 1.25 },
];

const TEXT_KEY = "eg-text";
const ZOOM_KEY = "eg-zoomfix";

function read(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key: string, value: string | null) {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch {
    /* storage unavailable: the setting lasts for this page only */
  }
}

/** Root size the stylesheet picks for a given window width (keep in step with index.css). */
function baseRoot(width: number) {
  return width < 640 ? 15 : Math.min(28, Math.max(16, 0.0045 * width + 9.5));
}

/**
 * Browser zoom estimate: below 1 when zoomed out. Chrome and Safari report the
 * screen width independent of page zoom, so a window wider than the screen
 * means the page is zoomed out. (Firefox scales both, so this stays at 1.)
 */
export function zoomFactor() {
  const sw = window.screen?.width ?? 0;
  const iw = window.innerWidth;
  if (!sw || !iw) return 1;
  const z = sw / iw;
  return z < 0.9 ? z : 1;
}

interface State { text: TextSize; zoomFix: boolean; zoom: number }

let state: State = {
  text: (read(TEXT_KEY) as TextSize) || "default",
  zoomFix: read(ZOOM_KEY) === "on",
  zoom: typeof window === "undefined" ? 1 : zoomFactor(),
};
const listeners = new Set<() => void>();

function apply() {
  const factor = TEXT_SIZES.find((t) => t.value === state.text)?.factor ?? 1;
  let scale = factor;
  if (state.zoomFix && state.zoom < 1) {
    // Size the page as it would look at 100% zoom on this screen.
    const wanted = baseRoot(window.screen.width) / state.zoom;
    scale *= Math.min(2.5, Math.max(1, wanted / baseRoot(window.innerWidth)));
  }
  document.documentElement.style.setProperty("--ui-scale", scale.toFixed(3));
}

function set(next: Partial<State>) {
  state = { ...state, ...next };
  apply();
  listeners.forEach((l) => l());
}

if (typeof window !== "undefined") {
  window.addEventListener("resize", () => {
    const zoom = zoomFactor();
    if (Math.abs(zoom - state.zoom) > 0.01) set({ zoom });
    else apply();
  });
}

export function setTextSize(text: TextSize) {
  write(TEXT_KEY, text === "default" ? null : text);
  set({ text });
}

export function setZoomFix(on: boolean) {
  write(ZOOM_KEY, on ? "on" : null);
  set({ zoomFix: on });
}

export function useUiScale() {
  return useSyncExternalStore(
    (cb) => { listeners.add(cb); return () => listeners.delete(cb); },
    () => state,
  );
}
