"use client";

import { useState, type ReactNode } from "react";
import clsx from "clsx";
import { ChevronLeft, ChevronRight } from "lucide-react";
import type { CalendarEvent, EventKind } from "@/lib/types";
import { dayLabel, isoDay } from "@/lib/format";
import { Badge, Button } from "./ui";

export const KIND: Record<EventKind, { chip: string; dot: string; label: string; tone: "rose" | "emerald" | "indigo" }> = {
  exam: { chip: "bg-rose-100 text-rose-900", dot: "bg-rose-500", label: "Exam", tone: "rose" },
  holiday: { chip: "bg-emerald-100 text-emerald-900", dot: "bg-emerald-500", label: "Holiday", tone: "emerald" },
  event: { chip: "bg-indigo-100 text-indigo-900", dot: "bg-indigo-500", label: "Other date", tone: "indigo" },
};

const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

/** Entries that include the given day (an entry can span several days). */
export const eventsOn = (events: CalendarEvent[], iso: string) =>
  events.filter((e) => e.start_date <= iso && iso <= e.end_date);

/** A month grid. Pressing a day selects it; the page decides what to show for the selected day. */
export function MonthCalendar({
  events, selected, onSelect,
}: { events: CalendarEvent[]; selected: string; onSelect: (iso: string) => void }) {
  const todayIso = isoDay(new Date());
  const [y0, m0] = selected.split("-").map(Number);
  const [view, setView] = useState({ y: y0, m: m0 - 1 });

  const first = new Date(view.y, view.m, 1);
  const lead = (first.getDay() + 6) % 7; // Monday first
  const days = new Date(view.y, view.m + 1, 0).getDate();
  const cells: (string | null)[] = [
    ...Array(lead).fill(null),
    ...Array.from({ length: days }, (_, i) => isoDay(new Date(view.y, view.m, i + 1))),
  ];
  while (cells.length % 7) cells.push(null);

  const go = (delta: number) => {
    const d = new Date(view.y, view.m + delta, 1);
    setView({ y: d.getFullYear(), m: d.getMonth() });
  };
  const jump = (iso: string) => {
    if (!iso) return;
    const [y, m] = iso.split("-").map(Number);
    setView({ y, m: m - 1 });
    onSelect(iso);
  };

  const title = first.toLocaleDateString("en-IN", { month: "long", year: "numeric" });

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Button variant="secondary" onClick={() => go(-1)} aria-label="Previous month"><ChevronLeft className="h-4 w-4" aria-hidden /></Button>
        <h2 className="min-w-40 text-center text-lg font-semibold text-slate-900" aria-live="polite">{title}</h2>
        <Button variant="secondary" onClick={() => go(1)} aria-label="Next month"><ChevronRight className="h-4 w-4" aria-hidden /></Button>
        <Button variant="ghost" onClick={() => jump(todayIso)}>Today</Button>
        <label className="ml-auto flex items-center gap-2 text-sm text-slate-600">
          Go to date
          <input
            type="date" value={selected} onChange={(e) => jump(e.target.value)} min="2000-01-01" max="2100-12-31"
            className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30"
          />
        </label>
      </div>

      <div role="grid" aria-label={title} className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        <div role="row" className="grid grid-cols-7 border-b border-slate-200 bg-slate-50 text-center text-xs font-medium text-slate-500">
          {DAY_NAMES.map((d) => <div key={d} role="columnheader" className="py-2">{d}</div>)}
        </div>
        <div className="grid grid-cols-7">
          {cells.map((iso, i) => {
            if (!iso) return <div key={`blank-${i}`} role="gridcell" className="min-h-20 border-b border-r border-slate-100 bg-slate-50/50" />;
            const here = eventsOn(events, iso);
            const weekend = i % 7 >= 5;
            const day = Number(iso.slice(8));
            return (
              <button
                key={iso}
                role="gridcell"
                onClick={() => onSelect(iso)}
                aria-selected={iso === selected}
                aria-label={`${dayLabel(iso)}${iso === todayIso ? ", today" : ""}${here.length ? `. ${here.map((e) => `${e.kind_name}: ${e.title}`).join("; ")}` : ""}`}
                className={clsx(
                  "flex min-h-20 flex-col items-stretch gap-0.5 border-b border-r border-slate-100 p-1 text-left align-top transition-colors",
                  "focus:z-10 focus:outline-none focus:ring-2 focus:ring-inset focus:ring-indigo-500",
                  iso === selected ? "bg-indigo-50" : weekend ? "bg-slate-50 hover:bg-slate-100" : "hover:bg-slate-50",
                )}
              >
                <span className={clsx(
                  "flex h-6 w-6 items-center justify-center rounded-full text-xs font-medium",
                  iso === todayIso ? "bg-indigo-600 text-white" : "text-slate-700",
                )}>{day}</span>
                {here.slice(0, 2).map((e) => (
                  <span key={e.id} className={clsx("truncate rounded px-1 py-0.5 text-[11px] leading-tight", KIND[e.kind].chip)}>{e.title}</span>
                ))}
                {here.length > 2 && <span className="px-1 text-[11px] text-slate-500">+{here.length - 2} more</span>}
              </button>
            );
          })}
        </div>
      </div>

      <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
        {(Object.keys(KIND) as EventKind[]).map((k) => (
          <span key={k} className="inline-flex items-center gap-1.5"><span className={clsx("h-3 w-3 rounded-sm", KIND[k].dot)} />{KIND[k].label}</span>
        ))}
      </p>
    </div>
  );
}

/** One entry's details. `actions` is where a parent's Edit button goes. */
export function EventCard({ e, actions, children }: { e: CalendarEvent; actions?: ReactNode; children?: ReactNode }) {
  const days = e.start_date === e.end_date ? dayLabel(e.start_date) : `${dayLabel(e.start_date)} to ${dayLabel(e.end_date)}`;
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={KIND[e.kind].tone}>{e.kind_name}</Badge>
        {e.subject_name && <Badge>{e.subject_name}</Badge>}
        <span className="text-xs text-slate-500">{e.child_name ? `For ${e.child_name}` : "For every child"}</span>
      </div>
      <p className="mt-1.5 font-semibold text-slate-900">{e.title}</p>
      <p className="text-slate-600">{days}</p>
      {e.chapters.length > 0 && (
        <p className="mt-1 text-slate-600"><span className="font-medium text-slate-700">Covers:</span> {e.chapters.map((c) => `${c.chapter_no}. ${c.title}`).join("; ")}</p>
      )}
      {e.syllabus_text && (
        <p className="mt-1 text-xs text-slate-500">
          Syllabus added{e.chapters.length ? `: ${e.chapters.length} chapter${e.chapters.length === 1 ? "" : "s"} found` : ""}
          {e.syllabus_unmatched.length > 0 && <> · not found in the question bank: {e.syllabus_unmatched.join("; ")}</>}
        </p>
      )}
      {e.notes && <p className="mt-1 whitespace-pre-wrap text-slate-600">{e.notes}</p>}
      {children}
      {actions && <div className="mt-3 flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

/** The next few entries from today on, so nothing coming up is missed. */
export function UpcomingList({ events, onPick }: { events: CalendarEvent[]; onPick: (iso: string) => void }) {
  const today = isoDay(new Date());
  const next = events.filter((e) => e.end_date >= today).sort((a, b) => a.start_date.localeCompare(b.start_date)).slice(0, 8);
  if (!next.length) return <p className="text-sm text-slate-500">Nothing coming up.</p>;
  const daysTo = (iso: string) => Math.round((new Date(iso).getTime() - new Date(today).getTime()) / 86_400_000);
  return (
    <ul className="divide-y divide-slate-100">
      {next.map((e) => {
        const n = daysTo(e.start_date);
        return (
          <li key={e.id}>
            <button onClick={() => onPick(e.start_date < today ? today : e.start_date)} className="flex w-full items-center gap-3 py-2 text-left hover:bg-slate-50">
              <span className={clsx("h-2.5 w-2.5 shrink-0 rounded-full", KIND[e.kind].dot)} aria-hidden />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-medium text-slate-900">{e.title}</span>
                <span className="block text-xs text-slate-500">{e.kind_name} · {dayLabel(e.start_date)}{e.child_name ? ` · ${e.child_name}` : ""}</span>
              </span>
              <span className="shrink-0 text-xs font-medium text-slate-600">{n <= 0 ? "now" : n === 1 ? "tomorrow" : `in ${n} days`}</span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
