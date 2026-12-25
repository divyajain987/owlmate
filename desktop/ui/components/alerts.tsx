"use client";

import { useCallback, useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import clsx from "clsx";
import { BellRing } from "lucide-react";
import { api } from "@/lib/api";
import type { AlertItem, MuteAction } from "@/lib/types";
import { Button } from "./ui";

const TONE: Record<AlertItem["kind"], string> = {
  exam_soon: "border-indigo-200 bg-indigo-50",
  low_preparation: "border-amber-200 bg-amber-50",
  no_practice: "border-rose-200 bg-rose-50",
};

/**
 * Reminders shown when a parent or child is in the app. A parent can also snooze or turn off an exam's
 * reminders here (the same choice offered in the email).
 */
export function AlertsBanner({ role }: { role: "parent" | "child" }) {
  const pathname = usePathname();
  const [items, setItems] = useState<AlertItem[]>([]);
  const [all, setAll] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api.get<AlertItem[]>("/alerts").then(setItems).catch(() => setItems([]));
  }, []);
  useEffect(() => { load(); }, [load, pathname]);

  async function done(id: number) {
    await api.post(`/alerts/${id}/read`).catch(() => undefined);
    load();
  }
  async function doneAll() {
    await api.post("/alerts/read-all").catch(() => undefined);
    load();
  }
  async function mute(eventId: number, action: MuteAction) {
    setBusy(true);
    await api.post(`/parent/calendar/events/${eventId}/reminders`, { action }).catch(() => undefined);
    setBusy(false);
    load();
  }

  if (!items.length) return null;
  const shown = all ? items : items.slice(0, 3);

  return (
    <section aria-label="Reminders" className="mb-6 space-y-2">
      <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
        <BellRing className="h-4 w-4 text-indigo-600" aria-hidden /> Reminders ({items.length})
        {items.length > 1 && <Button variant="ghost" className="ml-auto !px-2 !py-1 text-xs" onClick={doneAll}>Dismiss all</Button>}
      </div>
      <ul className="space-y-2">
        {shown.map((a) => (
          <li key={a.id} className={clsx("rounded-lg border p-3 text-sm", TONE[a.kind])}>
            <p className="font-semibold text-slate-900">{a.title}</p>
            <p className="mt-0.5 text-slate-700">{a.body}</p>
            <div className="mt-2 flex flex-wrap gap-1.5">
              <Button variant="secondary" className="!px-2.5 !py-1 text-xs" onClick={() => done(a.id)}>Got it</Button>
              {role === "parent" && (
                <>
                  <Button variant="secondary" className="!px-2.5 !py-1 text-xs" disabled={busy} onClick={() => mute(a.event_id, "snooze_1")}>Snooze 1 day</Button>
                  <Button variant="secondary" className="!px-2.5 !py-1 text-xs" disabled={busy} onClick={() => mute(a.event_id, "snooze_3")}>3 days</Button>
                  <Button variant="secondary" className="!px-2.5 !py-1 text-xs" disabled={busy} onClick={() => mute(a.event_id, "disable")}>Turn off for this exam</Button>
                </>
              )}
            </div>
          </li>
        ))}
      </ul>
      {items.length > 3 && (
        <button className="text-xs font-medium text-indigo-700 hover:underline" onClick={() => setAll((v) => !v)}>
          {all ? "Show fewer" : `Show ${items.length - 3} more`}
        </button>
      )}
    </section>
  );
}
