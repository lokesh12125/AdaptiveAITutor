// Answer drafts kept in this browser while a student types (survive refreshes
// and failed requests). Cleared on submit and on sign-out.

export const DRAFT_PREFIX = "eg-draft:";

export function readDraft(key?: string): string | null {
  if (!key) return null;
  try {
    return localStorage.getItem(DRAFT_PREFIX + key);
  } catch {
    return null;
  }
}

export function clearDraft(key: string) {
  try {
    localStorage.removeItem(DRAFT_PREFIX + key);
  } catch {
    /* storage unavailable */
  }
}

/** Remove every saved draft (on sign-out, so shared computers don't keep answers). */
export function clearAllDrafts() {
  try {
    Object.keys(localStorage).filter((k) => k.startsWith(DRAFT_PREFIX)).forEach((k) => localStorage.removeItem(k));
  } catch {
    /* storage unavailable */
  }
}
