export const pct = (p: number | null | undefined) => (p === null || p === undefined ? "–" : `${p}%`);

export const gradeLabel = (c: { grade: number; section: string | null }) =>
  `Grade ${c.grade}${c.section ? `-${c.section}` : ""}`;

export function shortDate(iso: string | null | undefined): string {
  if (!iso) return "–";
  const d = new Date(iso);
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

export function longDate(iso: string | null | undefined): string {
  if (!iso) return "–";
  return new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
}

export function cheer(percent: number): string {
  if (percent === 100) return "Perfect score!";
  if (percent >= 80) return "Great work!";
  if (percent >= 50) return "Good effort. Keep going!";
  return "Every mistake is a lesson. Try the wrong ones again.";
}

export function optionText(options: { key: string; text: string }[], key: string): string {
  const o = options.find((x) => x.key === key);
  return o ? `${o.key}. ${o.text}` : key;
}

export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return "never";
  const days = Math.floor((Date.now() - new Date(iso).getTime()) / 86_400_000);
  if (days <= 0) return "today";
  if (days === 1) return "yesterday";
  return `${days} days ago`;
}

/** 5 Mar 2026, from 2026-03-05 (read as a plain date, not shifted by time zone). */
export function dayLabel(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

export const isoDay = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
