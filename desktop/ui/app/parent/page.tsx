"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { gradeLabel, isoDay, pct, timeAgo } from "@/lib/format";
import type { Assignment, CalendarEvent, ChildProgress, ChildSummary } from "@/lib/types";
import { ActivityStrip } from "@/components/charts";
import { Alert, Badge, Card, EmptyState, LinkButton, Loading, PageHeader } from "@/components/ui";

interface Row { child: ChildSummary; progress: ChildProgress | null }

/** One line of "what needs you": tone says how urgent it is. */
interface Due { tone: "rose" | "amber" | "indigo" | "slate"; label: string; text: string; rank: number }

const daysFrom = (iso: string, today: string) => Math.round((new Date(`${iso}T00:00:00`).getTime() - new Date(`${today}T00:00:00`).getTime()) / 86400000);

/** What is coming up or waiting for one child: overdue and finished tests first, then exams and tests due soon. */
function dueFor(childId: number, tests: Assignment[], events: CalendarEvent[]): Due[] {
  const today = isoDay(new Date());
  const out: Due[] = [];
  for (const a of tests.filter((t) => t.student_id === childId)) {
    if (a.status === "assigned" && a.overdue) out.push({ tone: "rose", label: "Overdue", text: `${a.title} (was due ${a.due_label})`, rank: 0 });
    else if (a.status === "done" && a.submission === "submitted") out.push({ tone: "amber", label: "Enter marks", text: a.title, rank: 1 });
    else if (a.status === "assigned") out.push({ tone: "indigo", label: "Test due", text: `${a.title}, ${a.due_label}`, rank: 3 });
  }
  for (const e of events.filter((x) => x.kind === "exam" && (x.student_id === null || x.student_id === childId))) {
    const d = daysFrom(e.start_date, today);
    if (d >= 0 && d <= 14) out.push({ tone: d <= 3 ? "amber" : "slate", label: d === 0 ? "Exam today" : d === 1 ? "Exam tomorrow" : `Exam in ${d} days`, text: e.title, rank: 2 + d / 100 });
  }
  return out.sort((a, b) => a.rank - b.rank);
}

/** Days practised in the last 7 days and the 7 before, from the last four weeks of activity. */
function weeks(p: ChildProgress | null): { now: number; before: number; answers: number } {
  const a = p?.activity ?? [];
  const last = a.slice(-7), prev = a.slice(-14, -7);
  return { now: last.filter((d) => d.answers > 0).length, before: prev.filter((d) => d.answers > 0).length, answers: last.reduce((n, d) => n + d.answers, 0) };
}

export default function ParentHome() {
  const { me } = useAuth();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [tests, setTests] = useState<Assignment[]>([]);
  const [events, setEvents] = useState<CalendarEvent[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    (async () => {
      const children = await api.get<ChildSummary[]>("/parent/children");
      const progress = await Promise.all(
        children.map((c) => api.get<ChildProgress>(`/parent/children/${c.id}/progress`).catch(() => null)),
      );
      setRows(children.map((child, i) => ({ child, progress: progress[i] })));
      // what is due (these may fail without hiding the children)
      api.get<Assignment[]>("/parent/assignments").then(setTests).catch(() => undefined);
      api.get<CalendarEvent[]>("/parent/calendar").then(setEvents).catch(() => undefined);
    })().catch((e) => setError(e.message));
  }, []);

  if (error) return <Alert tone="error">{error}</Alert>;
  if (!rows || me?.role !== "parent") return <Loading />;

  return (
    <>
      <PageHeader
        title={`Hi ${me.profile.first_name}`}
        description="Your children and how they're doing. To keep their practice private, this area locks after 20 minutes without use."
        actions={<LinkButton href="/parent/add/">+ Add a child</LinkButton>}
      />
      {rows.length > 0 && (
        <div className="mb-5 flex flex-wrap gap-2" aria-label="Quick actions">
          <LinkButton href="/parent/study-plans/#tests">Make a practice test</LinkButton>
          <LinkButton href="/parent/content-library/" variant="secondary">Add a paper to the library</LinkButton>
          <LinkButton href="/parent/rewards/" variant="secondary">Stars and treats</LinkButton>
        </div>
      )}
      {rows.length === 0 ? (
        <EmptyState title="No children yet" action={<LinkButton href="/parent/add/">Add your first child</LinkButton>}>
          Add a child to give them a username and password. They can then log in and practise.
        </EmptyState>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {rows.map(({ child: c, progress: p }) => {
            const weak = p?.chapters.flatMap((ch) => ch.weak_sub_topics) ?? [];
            const wk = weeks(p);
            const due = dueFor(c.id, tests, events);
            return (
              <Card key={c.id} className="flex flex-col gap-4">
                <div className="flex items-start gap-3">
                  <span aria-hidden className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-lg font-semibold text-white">
                    {c.first_name.slice(0, 1).toUpperCase()}
                  </span>
                  <div className="min-w-0">
                    <h2 className="truncate font-semibold text-slate-900">{c.first_name} {c.last_name}</h2>
                    <p className="truncate text-sm text-slate-500">{gradeLabel(c)} · {c.school}</p>
                  </div>
                  {!c.has_password && <Badge tone="rose">No login yet</Badge>}
                </div>

                <dl className="grid grid-cols-3 gap-2 text-sm">
                  <div><dt className="text-xs text-slate-500">Latest score</dt><dd className="font-semibold tabular-nums">{c.latest_round ? pct(c.latest_round.percent) : "–"}</dd></div>
                  <div><dt className="text-xs text-slate-500">This week</dt><dd className="font-semibold tabular-nums">{wk.now} of 7 days</dd>
                    {p && <dd className="text-xs text-slate-500">{wk.now > wk.before ? "more than" : wk.now < wk.before ? "fewer than" : "same as"} last week ({wk.before})</dd>}</div>
                  <div><dt className="text-xs text-slate-500">Last practised</dt><dd className="font-semibold">{timeAgo(c.last_practised)}</dd></div>
                </dl>

                {due.length > 0 && (
                  <div aria-label={`What needs attention for ${c.first_name}`} className="rounded-lg bg-slate-50 p-3">
                    <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">Needs you, or coming up</p>
                    <ul className="space-y-1.5 text-sm">
                      {due.slice(0, 3).map((d, i) => (
                        <li key={i} className="flex flex-wrap items-baseline gap-2"><Badge tone={d.tone}>{d.label}</Badge><span className="text-slate-800">{d.text}</span></li>
                      ))}
                    </ul>
                    {due.length > 3 && <p className="mt-1.5 text-xs text-slate-500">and {due.length - 3} more in <Link href="/parent/study-plans/" className="text-indigo-700 hover:underline">Tests and calendar</Link></p>}
                  </div>
                )}

                {p ? <ActivityStrip activity={p.activity} /> : null}

                {weak.length > 0 ? (
                  <p className="text-sm text-slate-700">
                    <span className="font-medium">Needs practice:</span>{" "}
                    {weak.slice(0, 2).map((w) => w.sub_topic).join(", ")}{weak.length > 2 ? ` and ${weak.length - 2} more` : ""}
                  </p>
                ) : c.answers === 0 ? (
                  <p className="text-sm text-slate-500">Hasn&apos;t practised yet.</p>
                ) : c.latest_round ? null : (
                  <p className="text-sm text-slate-500">{c.answers} answer{c.answers === 1 ? "" : "s"} so far, round not finished yet.</p>
                )}

                <div className="mt-auto flex flex-wrap gap-2">
                  <LinkButton href={`/parent/child/?id=${c.id}`}>View progress</LinkButton>
                  <LinkButton href="/parent/study-plans/#tests" variant="secondary">Make a test</LinkButton>
                  {!c.has_password && <LinkButton href={`/parent/child/login/?id=${c.id}`} variant="secondary">Set up login</LinkButton>}
                </div>
              </Card>
            );
          })}
        </div>
      )}
      <p className="mt-6 text-sm text-slate-500">
        Your name and login email are under <Link href="/parent/account/" className="text-indigo-700 hover:underline">Account</Link>.
      </p>
    </>
  );
}
