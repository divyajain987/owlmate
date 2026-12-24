"use client";

import clsx from "clsx";
import {
  Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import type { ChapterProgress, HistoryItem } from "@/lib/types";
import { shortDate } from "@/lib/format";

const INDIGO = "#4f46e5";
const SLATE = "#94a3b8";
const GRID = "#e2e8f0";

/** Best and latest score for each chapter that has been played. */
export function ChapterBars({ chapters }: { chapters: ChapterProgress[] }) {
  const data = chapters
    .filter((c) => c.rounds > 0)
    .map((c) => ({
      name: `${c.subject_name} ${c.chapter_no}`,
      title: c.title,
      Best: c.best_percent ?? 0,
      Latest: c.latest_percent ?? 0,
    }));
  if (!data.length) return <p className="py-10 text-center text-sm text-slate-500">Scores appear here after a full chapter round.</p>;
  return (
    <div role="img" aria-label={`Bar chart of best and latest score for ${data.length} chapters`} className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis dataKey="name" tick={{ fontSize: 12, fill: "#475569" }} tickLine={false} axisLine={{ stroke: GRID }} />
          <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 12, fill: "#475569" }} tickLine={false} axisLine={false} />
          <Tooltip formatter={(v) => `${v}%`} labelFormatter={(_, p) => p?.[0]?.payload?.title ?? ""} cursor={{ fill: "#f1f5f9" }} />
          <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
          <Bar dataKey="Best" fill={INDIGO} radius={[4, 4, 0, 0]} maxBarSize={36} isAnimationActive={false} />
          <Bar dataKey="Latest" fill={SLATE} radius={[4, 4, 0, 0]} maxBarSize={36} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Each finished round's score, in the order they were played. */
export function ScoreTrend({ history }: { history: HistoryItem[] }) {
  const data = history.map((h, i) => ({
    n: i + 1, percent: h.percent, date: shortDate(h.finished_at), title: h.chapter_title,
    detail: `${h.correct}/${h.total}${h.kind === "retry_wrong" ? " (retry)" : ""}`,
  }));
  if (data.length < 2) {
    return <p className="py-10 text-center text-sm text-slate-500">The trend appears after two finished rounds.</p>;
  }
  return (
    <div role="img" aria-label={`Line chart of the score in each of the last ${data.length} rounds`} className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis dataKey="n" tickFormatter={(n) => `#${n}`} tick={{ fontSize: 12, fill: "#475569" }} tickLine={false} axisLine={{ stroke: GRID }} minTickGap={16} />
          <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 12, fill: "#475569" }} tickLine={false} axisLine={false} />
          <Tooltip
            formatter={(v, _n, p) => [`${v}% (${p.payload.detail})`, "Score"]}
            labelFormatter={(_, p) => p?.[0]?.payload ? `Round ${p[0].payload.n} · ${p[0].payload.title} · ${p[0].payload.date}` : ""}
          />
          <Line type="monotone" dataKey="percent" stroke={INDIGO} strokeWidth={2} dot={{ r: 3 }} activeDot={{ r: 5 }} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

// ---- mastery heat map -----------------------------------------------------------------------

function cell(seen: number, right: number) {
  if (!seen) return { cls: "bg-slate-100 text-slate-400", label: "Not tried yet" };
  const p = right / seen;
  if (p >= 0.8) return { cls: "bg-emerald-500 text-white", label: "Strong" };
  if (p >= 0.6) return { cls: "bg-emerald-200 text-emerald-900", label: "Good" };
  if (p >= 0.4) return { cls: "bg-amber-200 text-amber-900", label: "Getting there" };
  return { cls: "bg-rose-300 text-rose-950", label: "Needs practice" };
}

/** One row per sub-topic, coloured by how much of it was right the last time. */
export function TopicHeatmap({ chapters }: { chapters: ChapterProgress[] }) {
  const rows = chapters.flatMap((c) => c.topics.map((t) => ({ ...t, chapter: c })));
  if (!rows.length) return <p className="py-6 text-center text-sm text-slate-500">No topics yet.</p>;
  return (
    <div>
      <ul className="divide-y divide-slate-100">
        {rows.map((t) => {
          const { cls, label } = cell(t.seen, t.right);
          return (
            <li key={`${t.chapter.key}:${t.sub_topic}`} className="flex items-center justify-between gap-3 py-2">
              <div className="min-w-0">
                <p className="truncate text-sm font-medium text-slate-800">{t.sub_topic}</p>
                <p className="truncate text-xs text-slate-500">{t.chapter.subject_name} {t.chapter.chapter_no} · {t.total} question{t.total === 1 ? "" : "s"}</p>
              </div>
              <span className={clsx("w-48 shrink-0 rounded-md px-2 py-1 text-center text-xs font-medium", cls)} title={label}>
                {t.seen ? `${t.right} of ${t.seen} right · ` : ""}{label}
              </span>
            </li>
          );
        })}
      </ul>
      <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
        {[["bg-emerald-500", "Strong (80%+)"], ["bg-emerald-200", "Good"], ["bg-amber-200", "Getting there"], ["bg-rose-300", "Needs practice"], ["bg-slate-200", "Not tried"]].map(([c, l]) => (
          <span key={l} className="inline-flex items-center gap-1.5"><span className={clsx("h-3 w-3 rounded-sm", c)} />{l}</span>
        ))}
      </p>
    </div>
  );
}

/** The last four weeks, one square per day, oldest first; darker means more answers. */
export function ActivityStrip({ activity }: { activity: { date: string; answers: number }[] }) {
  const max = Math.max(1, ...activity.map((a) => a.answers));
  const level = (n: number) =>
    n === 0 ? "bg-slate-100" : n / max > 0.66 ? "bg-indigo-700" : n / max > 0.33 ? "bg-indigo-500" : "bg-indigo-300";
  const total = activity.reduce((s, a) => s + a.answers, 0);
  return (
    <div>
      <div className="flex flex-wrap gap-1" role="img" aria-label={`Activity over the last four weeks: ${total} answers`}>
        {activity.map((a) => (
          <span key={a.date} title={`${a.date}: ${a.answers} answer${a.answers === 1 ? "" : "s"}`}
                className={clsx("h-5 w-5 rounded", level(a.answers))} />
        ))}
      </div>
      <p className="mt-2 text-xs text-slate-500">
        {total} answer{total === 1 ? "" : "s"} in the last 4 weeks (oldest on the left, today on the right)
      </p>
    </div>
  );
}
