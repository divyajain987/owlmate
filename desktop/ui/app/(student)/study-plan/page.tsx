"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { dayLabel, isoDay } from "@/lib/format";
import type { CalendarEvent } from "@/lib/types";
import { EventCard, MonthCalendar, UpcomingList, eventsOn } from "@/components/calendar";
import { PreparationToggle } from "@/components/preparation";
import { MyTests } from "@/components/my-tests";
import { Alert, Badge, Card, Loading, PageHeader, SectionTitle } from "@/components/ui";

/** The student's Study plan: the academic calendar their parent built, read only. */
export default function StudyPlanPage() {
  const [events, setEvents] = useState<CalendarEvent[] | null>(null);
  const [selected, setSelected] = useState(isoDay(new Date()));
  const [error, setError] = useState("");

  useEffect(() => { api.get<CalendarEvent[]>("/calendar").then(setEvents).catch((e) => setError(e.message)); }, []);

  if (error) return <Alert tone="error">{error}</Alert>;
  if (!events) return <Loading />;
  const day = eventsOn(events, selected);

  return (
    <>
      <PageHeader title="My tests and exams" description="Practice tests to complete, and your exams and holidays for the year. Your parent keeps this up to date." />
      <div className="mb-6"><MyTests /></div>
      {events.length === 0 && (
        <Alert tone="info" className="mb-4">Nothing is in your calendar yet. Ask a parent to add your exam dates in their Study plan page.</Alert>
      )}
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <MonthCalendar events={events} selected={selected} onSelect={setSelected} />
        <aside aria-label={`Entries for ${dayLabel(selected)}`}>
          <h2 className="mb-2 text-sm font-semibold text-slate-900">{dayLabel(selected)}</h2>
          {day.length === 0 ? (
            <p className="rounded-lg border border-dashed border-slate-300 p-4 text-sm text-slate-500">Nothing on this day.</p>
          ) : (
            <ul className="space-y-3">{day.map((e) => <li key={e.id}><EventCard e={e}>{e.kind === "exam" && <PreparationToggle eventId={e.id} parent={false} />}</EventCard></li>)}</ul>
          )}
        </aside>
      </div>

      <SectionTitle>Coming up</SectionTitle>
      <Card><UpcomingList events={events} onPick={setSelected} /></Card>

      <Alert tone="info" className="mt-8">
        <Badge tone="amber">Coming later</Badge>{" "}
        A day-by-day plan that tells you what to study for each exam is planned for Phase 3.
      </Alert>
    </>
  );
}
