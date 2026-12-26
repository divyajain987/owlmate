"use client";

import { useState } from "react";
import clsx from "clsx";
import { api } from "@/lib/api";
import type { ChapterStatus, Preparation } from "@/lib/types";
import { Alert, Button, ProgressBar } from "./ui";

const STATUS: Record<ChapterStatus, { label: string; cls: string }> = {
  not_started: { label: "Not started", cls: "bg-slate-100 text-slate-700" },
  weak: { label: "Needs work", cls: "bg-rose-100 text-rose-900" },
  in_progress: { label: "Still to finish", cls: "bg-amber-100 text-amber-900" },
  covered: { label: "Done, going well", cls: "bg-emerald-100 text-emerald-900" },
};

/** For one child: how much of an exam's syllabus is practised, what is left, and what went badly. */
export function PreparationPanel({ p, self = false }: { p: Preparation; self?: boolean }) {
  const who = self ? "You" : p.first_name;
  const verb = self ? "have" : "has";
  if (!p.measured) {
    return (
      <p className="text-sm text-slate-600">
        This exam has no chapters or subject, so there is nothing to measure. Add its syllabus to see how {self ? "you are" : `${p.first_name} is`} doing.
      </p>
    );
  }
  const left = (p.chapters ?? []).filter((c) => c.status !== "covered");
  return (
    <div className="text-sm">
      <p className="font-medium text-slate-900">
        {who} {verb} tried {p.seen} of {p.total} practice questions ({Math.round(100 * (p.coverage ?? 0))}%), and {Math.round(100 * (p.accuracy ?? 0))}% of those were right.
      </p>
      <div className="mt-1.5">
        <ProgressBar value={100 * (p.coverage ?? 0)} label={`${who} ${verb} tried ${Math.round(100 * (p.coverage ?? 0))}% of the questions`} />
        <p className="mt-1 text-xs text-slate-500">
          {p.days_left > 0 ? `About ${Math.round(100 * (p.wanted_coverage ?? 0))}% should be tried by now, with ${p.days_left} day${p.days_left === 1 ? "" : "s"} to go.` : "The exam is here."}
          {p.ready && " That is well prepared."}
        </p>
      </div>
      <ul className="mt-3 divide-y divide-slate-100 rounded-lg border border-slate-200">
        {(p.chapters ?? []).map((c) => (
          <li key={c.key} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
            <span className="min-w-0">
              <span className="block font-medium text-slate-900">{c.chapter_no}. {c.title}</span>
              <span className="block text-xs text-slate-500">
                {c.subject_name} · {c.seen} of {c.total} tried{c.seen ? `, ${c.right} right` : ""}
              </span>
            </span>
            <span className={clsx("shrink-0 rounded-md px-2 py-0.5 text-xs font-medium", STATUS[c.status].cls)}>{STATUS[c.status].label}</span>
          </li>
        ))}
      </ul>
      {left.length > 0 && (
        <p className="mt-2 text-xs text-slate-600">
          {left.length} of {(p.chapters ?? []).length} chapter{(p.chapters ?? []).length === 1 ? "" : "s"} still need practice.
        </p>
      )}
    </div>
  );
}

/** A button that loads and shows the preparation. `parent` fetches one entry per child; a student fetches their own. */
export function PreparationToggle({ eventId, parent }: { eventId: number; parent: boolean }) {
  const [items, setItems] = useState<Preparation[] | null>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function toggle() {
    if (open) { setOpen(false); return; }
    setBusy(true);
    setError("");
    try {
      if (parent) setItems(await api.get<Preparation[]>(`/parent/calendar/events/${eventId}/preparation`));
      else setItems([await api.get<Preparation>(`/calendar/events/${eventId}/preparation`)]);
      setOpen(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't load that.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-3">
      <Button variant="secondary" onClick={toggle} loading={busy}>{open ? "Hide preparation" : parent ? "How prepared are they?" : "How ready am I?"}</Button>
      {error && <Alert tone="error" className="mt-2">{error}</Alert>}
      {open && items && (
        <div className="mt-3 space-y-4">
          {items.length === 0 && <p className="text-sm text-slate-600">No children to measure.</p>}
          {items.map((p) => <PreparationPanel key={p.student_id} p={p} self={!parent} />)}
        </div>
      )}
    </div>
  );
}
