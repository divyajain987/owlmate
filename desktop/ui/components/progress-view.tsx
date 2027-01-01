"use client";

import { useState } from "react";
import Link from "next/link";
import clsx from "clsx";
import type { Progress, SubjectSummary } from "@/lib/types";
import { nextGoal, pct, subjectLook } from "@/lib/format";
import { ActivityStrip, ChapterBars, ScoreTrend, TopicHeatmap } from "./charts";
import { Alert, Card, EmptyState, Loading, ProgressBar, ResetSelections, SectionTitle, Stat } from "./ui";

/**
 * Everything about one student's progress, overall or for one subject (tabs along the top).
 * `roundHref` says where a finished round's review lives; `load` fetches a subject's view.
 */
export function ProgressView({
  p, roundHref, load,
}: {
  p: Progress;
  roundHref: (roundId: number) => string;
  load: (subject: string | null) => Promise<Progress>;
}) {
  const [subject, setSubject] = useState<string | null>(null);
  const [views, setViews] = useState<Record<string, Progress>>({ all: p });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function choose(next: string | null) {
    setSubject(next);
    setError("");
    const key = next ?? "all";
    if (views[key]) return;
    setLoading(true);
    try {
      const v = await load(next);
      setViews((all) => ({ ...all, [key]: v }));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't load that subject.");
    } finally {
      setLoading(false);
    }
  }

  const cur = views[subject ?? "all"];
  const subjects = p.subjects;
  const name = subject ? subjects.find((s) => s.subject === subject)?.subject_name ?? subject : "all subjects";

  return (
    <>
      <div className="mb-5 flex flex-wrap items-center gap-2">
      <div role="tablist" aria-label="Subject" className="flex flex-wrap gap-1 rounded-lg bg-slate-100 p-1">
        {[{ subject: null, label: "Overall" }, ...subjects.map((s) => ({ subject: s.subject as string | null, label: s.subject_name }))].map((t) => (
          <button
            key={t.subject ?? "all"}
            role="tab"
            aria-selected={subject === t.subject}
            onClick={() => choose(t.subject)}
            className={clsx(
              "rounded-md px-3 py-1.5 text-sm font-medium",
              subject === t.subject ? "bg-white text-slate-900 shadow-sm" : "text-slate-600 hover:text-slate-900",
            )}
          >
            {t.label}
          </button>
        ))}
      </div>
      <ResetSelections onReset={() => choose(null)} disabled={subject === null} />
      </div>

      {error && <Alert tone="error" className="mb-4">{error}</Alert>}
      {!cur ? (loading ? <Loading /> : null) : (
        <View p={cur} subject={subject} name={name} subjects={subjects} roundHref={roundHref} onOpen={choose} />
      )}
    </>
  );
}

function View({
  p, subject, name, subjects, roundHref, onOpen,
}: {
  p: Progress; subject: string | null; name: string; subjects: SubjectSummary[];
  roundHref: (roundId: number) => string; onOpen: (subject: string) => void;
}) {
  const started = p.chapters.filter((c) => c.rounds > 0);
  const weak = p.chapters.flatMap((c) => c.weak_sub_topics.map((w) => ({ ...w, chapter: c })));
  // A topic is a strength when at least two of its questions were tried and 80% or more were right the last time.
  const strong = p.chapters.flatMap((c) => c.topics.filter((t) => t.seen >= 2 && t.right / t.seen >= 0.8).map((t) => ({ ...t, chapter: c })))
    .sort((a, b) => b.right / b.seen - a.right / a.seen || b.seen - a.seen);
  const rows = subject ? p.chapters : p.chapters.filter((c) => c.rounds > 0 || c.seen > 0);

  return (
    <>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat value={p.days_practised} label="days practised" />
        <Stat value={p.answers} label="answers given" />
        <Stat value={started.length} label="chapters started" />
        <Stat value={p.history.length} label="rounds finished" />
      </div>

      {!subject && (
        <>
          <SectionTitle hint="Open a subject to see its chapters and topics">Subjects at a glance</SectionTitle>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {subjects.map((s) => (
              <button
                key={s.subject}
                onClick={() => onOpen(s.subject)}
                className="rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm hover:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <div className="flex items-center gap-3">
                  <span aria-hidden className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-xl font-bold ${subjectLook(s.subject).tile}`}>{subjectLook(s.subject).icon}</span>
                  <div>
                    <p className="font-semibold text-slate-900">{s.subject_name}</p>
                    <p className="text-xs text-slate-500">✅ {s.mastered} right so far</p>
                  </div>
                </div>
                <div className="mt-3">
                  <ProgressBar value={nextGoal(s.mastered).done * 10} label={`${s.subject_name}: ${nextGoal(s.mastered).text}`} />
                  <p className="mt-1 text-xs text-slate-600">🎯 {nextGoal(s.mastered).text}</p>
                </div>
              </button>
            ))}
          </div>
        </>
      )}

      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-1 font-semibold text-slate-900">Score by chapter{subject ? `: ${name}` : ""}</h2>
          <p className="mb-3 text-xs text-slate-500">Best and latest score in rounds on each chapter.</p>
          <ChapterBars chapters={p.chapters} />
        </Card>
        <Card>
          <h2 className="mb-1 font-semibold text-slate-900">Score over time{subject ? `: ${name}` : ""}</h2>
          <p className="mb-3 text-xs text-slate-500">Each finished round, oldest first.</p>
          <ScoreTrend history={p.history} />
        </Card>
      </div>

      <SectionTitle>Practice in the last 4 weeks{subject ? `: ${name}` : ""}</SectionTitle>
      <Card><ActivityStrip activity={p.activity} /></Card>

      <SectionTitle hint="From the last answer to each question">Topic mastery{subject ? `: ${name}` : ", overall"}</SectionTitle>
      {subject ? (
        <Card><TopicHeatmap chapters={p.chapters} /></Card>
      ) : (
        <Card>
          <p className="mb-3 text-sm text-slate-600">
            Overall, a question counts as mastered when the last answer to it was right. Each topic is on its subject&apos;s tab.
          </p>
          <MasteryByTopic p={p} onOpen={onOpen} />
        </Card>
      )}

      <SectionTitle hint="From practice rounds and from practice tests a parent has marked">Going well{subject ? `: ${name}` : ""}</SectionTitle>
      {strong.length ? (
        <Card>
          <ul className="divide-y divide-slate-100">
            {strong.slice(0, 12).map((t) => (
              <li key={`${t.chapter.key}:${t.sub_topic}`} className="flex flex-wrap items-baseline justify-between gap-2 py-2 text-sm">
                <span><span className="font-medium text-slate-900">{t.sub_topic}</span>
                  <span className="text-slate-500"> · {t.chapter.subject_name} chapter {t.chapter.chapter_no}</span></span>
                <span className="text-emerald-700">{t.right} of {t.seen} right last time</span>
              </li>
            ))}
          </ul>
        </Card>
      ) : (
        <EmptyState title="No strengths to show yet">A topic shows here once at least two of its questions have been tried and most were right.</EmptyState>
      )}

      <SectionTitle>Needs more practice{subject ? `: ${name}` : ""}</SectionTitle>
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

      <SectionTitle hint={subject ? undefined : "Chapters tried so far. Open a subject for every chapter."}>Chapters</SectionTitle>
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
            {rows.length === 0 && (
              <tr><td colSpan={5} className="px-4 py-6 text-center text-slate-500">No chapters tried yet.</td></tr>
            )}
            {rows.map((c) => (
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

/** Overall mastery: for each subject, its strongest and weakest topics so far (chapters of the overall view). */
function MasteryByTopic({ p, onOpen }: { p: Progress; onOpen: (subject: string) => void }) {
  const bySubject = new Map<string, Progress["chapters"]>();
  for (const c of p.chapters) bySubject.set(c.subject, [...(bySubject.get(c.subject) ?? []), c]);
  const rows = [...bySubject.entries()].map(([subject, chapters]) => {
    const topics = chapters.flatMap((c) => c.topics);
    const tried = topics.filter((t) => t.seen > 0);
    const strong = tried.filter((t) => t.right / t.seen >= 0.8).length;
    const weak = tried.filter((t) => t.right / t.seen < 0.6).length;
    return { subject, name: chapters[0].subject_name, total: topics.length, tried: tried.length, strong, weak };
  });
  if (!rows.length) return <p className="py-4 text-center text-sm text-slate-500">No topics yet.</p>;
  return (
    <ul className="divide-y divide-slate-100">
      {rows.map((r) => (
        <li key={r.subject} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
          <button onClick={() => onOpen(r.subject)} className="font-medium text-indigo-700 hover:underline">{r.name}</button>
          <span className="flex flex-wrap gap-x-4 gap-y-1 text-slate-600">
            <span>{r.total} topics</span>
            <span>{r.tried} tried</span>
            <span className="text-emerald-700">{r.strong} strong</span>
            <span className={r.weak ? "text-rose-700" : ""}>{r.weak} need practice</span>
          </span>
        </li>
      ))}
    </ul>
  );
}
