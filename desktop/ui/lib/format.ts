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

/** A picture and a colour for each subject, so a child can tell them apart at a glance. */
export const SUBJECTS_LOOK: Record<string, { icon: string; tile: string; bar: string }> = {
  maths: { icon: "🔢", tile: "bg-sky-100", bar: "bg-sky-500" },
  science: { icon: "🔬", tile: "bg-emerald-100", bar: "bg-emerald-500" },
  "social-science": { icon: "🌍", tile: "bg-amber-100", bar: "bg-amber-500" },
  english: { icon: "📖", tile: "bg-rose-100", bar: "bg-rose-500" },
  hindi: { icon: "अ", tile: "bg-orange-100", bar: "bg-orange-500" },
  sanskrit: { icon: "🪔", tile: "bg-violet-100", bar: "bg-violet-500" },
};
export const subjectLook = (subject: string) => SUBJECTS_LOOK[subject] ?? { icon: "📚", tile: "bg-slate-100", bar: "bg-indigo-500" };

/** A small goal instead of a big total: the next round number of right answers (10, 20, 30...), and how many are left. */
export function nextGoal(mastered: number): { target: number; left: number; done: number; text: string } {
  const target = (Math.floor(mastered / 10) + 1) * 10;
  const left = target - mastered;
  return {
    target, left, done: mastered % 10,
    text: mastered === 0 ? "Goal: get 10 questions right" : `${left} more right ${left === 1 ? "answer" : "answers"} to reach ${target}`,
  };
}
