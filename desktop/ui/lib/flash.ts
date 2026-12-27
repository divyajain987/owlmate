// One-time messages that survive a page change ("Saved.", "Please log in again.").
const KEY = "owlmate.flash";

export function setFlash(message: string) {
  try { sessionStorage.setItem(KEY, message); } catch { /* private mode: no message, no harm */ }
}

export function takeFlash(): string | null {
  try {
    const m = sessionStorage.getItem(KEY);
    if (m) sessionStorage.removeItem(KEY);
    return m;
  } catch {
    return null;
  }
}
