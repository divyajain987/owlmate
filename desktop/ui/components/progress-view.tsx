"use client";

import Link from "next/link";
import type { Progress } from "@/lib/types";
import { pct } from "@/lib/format";
import { ActivityStrip, ChapterBars, ScoreTrend, TopicHeatmap } from "./charts";
import { Card, EmptyState, SectionTitle, Stat } from "./ui";

/** Everything about one student's progress. `roundHref` says where a finished round's review lives. */
export function ProgressView({ p, roundHref }: { p: Progress; roundHref: (roundId: number) => string }) {
  const started = p.chapters.filter((c) => c.rounds > 0);
  const weak = p.chapters.flatMap((c) => c.weak_sub_topics.map((w) => ({ ...w, chapter: c })));

  return (
    <>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat value={p.days_practised} label="days practised" />
        <Stat value={p.answers} label="answers given" />
        <Stat value={started.length} label="chapters started" />
        <Stat value={p.history.length} label="rounds finished" />
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-1 font-semibold text-slate-900">Score by chapter</h2>
          <p className="mb-3 text-xs text-slate-500">Best and latest score in full chapter rounds.</p>
          <ChapterBars chapters={p.chapters} />
        </Card>
        <Card>
          <h2 className="mb-1 font-semibold text-slate-900">Score over time</h2>
          <p className="mb-3 text-xs text-slate-500">Each finished round, oldest first.</p>
          <ScoreTrend history={p.history} />
        </Card>
      </div>

      <SectionTitle>Practice in the last 4 weeks</SectionTitle>
      <Card><ActivityStrip activity={p.activity} /></Card>

      <SectionTitle hint="From the last answer to each question">Topic mastery</SectionTitle>
      <Card><TopicHeatmap chapters={p.chapters} /></Card>

      <SectionTitle>Needs more practice</SectionTitle>
      {weak.length ? (
        <Card>
          <ul className="divide-y divide-slate-100">
            {weak.map((w) => (
              <li key={`${w.chapter.key}:${w.sub_topic}`} className="flex flex-wrap items-baseline justify-between gap-2 py-2 text-sm">
                <span><span className="font-medium text-slate-900">{w.sub_topic}</span>
                  <span className="text-slate-500"> · {w.chapter.subject_name} chapter {w.chapter.chapter_no}</span></span>
                <span className="text-rose-700">{w.right} of {w.seen} right last time</span>
              </li>
            ))}
          </ul>
        </Card>
      ) : (
        <EmptyState title={started.length ? "Nothing weak right now" : "Nothing to show yet"}>
          {started.length ? "Every topic that has been tried is going well." : "Play a round to see which topics need work."}
        </EmptyState>
      )}

      <SectionTitle>Chapters</SectionTitle>
      <Card className="overflow-x-auto !p-0">
        <table className="w-full min-w-[32rem] text-left text-sm">
          <thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-3 font-medium">Chapter</th>
              <th className="px-4 py-3 font-medium">Rounds</th>
              <th className="px-4 py-3 font-medium">Best</th>
              <th className="px-4 py-3 font-medium">Latest</th>
              <th className="px-4 py-3 font-medium">Mastered</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {p.chapters.map((c) => (
              <tr key={c.key}>
                <td className="px-4 py-3 font-medium text-slate-900">{c.subject_name} {c.chapter_no}: {c.title}</td>
                <td className="px-4 py-3 tabular-nums">{c.rounds}</td>
                <td className="px-4 py-3 tabular-nums">{pct(c.best_percent)}</td>
                <td className="px-4 py-3 tabular-nums">
                  {c.latest_round_id ? <Link className="text-indigo-700 hover:underline" href={roundHref(c.latest_round_id)}>{pct(c.latest_percent)}</Link> : "–"}
                </td>
                <td className="px-4 py-3 tabular-nums">{c.mastered} / {c.practice_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </>
  );
}
