"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import clsx from "clsx";
import Link from "next/link";
import { Bell } from "lucide-react";
import { api } from "@/lib/api";
import type { AlertItem, MuteAction, NoticeItem, RoundStart } from "@/lib/types";
import { Button } from "./ui";

const ICON: Record<AlertItem["kind"], string> = { exam_soon: "📅", low_preparation: "🎯", no_practice: "✏️" };
const TONE: Record<AlertItem["kind"], string> = {
  exam_soon: "border-indigo-200 bg-indigo-50",
  low_preparation: "border-amber-200 bg-amber-50",
  no_practice: "border-rose-200 bg-rose-50",
};


/**
 * The bell beside the person's name. A number on it says how many reminders are waiting; pressing it
 * opens them. Once per browser session, the list opens by itself when there is something new, so a
 * reminder isn't missed after logging in. A parent can also snooze or turn off an exam's reminders here.
 */
export function AlertsBell({ role }: { role: "parent" | "child" | "admin" }) {
  const pathname = usePathname();
  const router = useRouter();
  const [items, setItems] = useState<AlertItem[]>([]);
  const [notices, setNotices] = useState<NoticeItem[]>([]);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  const load = useCallback(async () => {
    // exam reminders are for parents and children; notices (a report was sent or decided, a treat was asked for) for everyone
    const [next, news] = await Promise.all([
      role === "admin" ? Promise.resolve([] as AlertItem[]) : api.get<AlertItem[]>("/alerts?history=1").catch(() => [] as AlertItem[]),
      api.get<NoticeItem[]>("/notices?history=1").catch(() => [] as NoticeItem[]),
    ]);
    setItems(next);
    setNotices(news);

  }, [role]);

  useEffect(() => { load(); }, [load, pathname]);
  useEffect(() => {
    const t = setInterval(load, 5 * 60 * 1000);
    return () => clearInterval(t);
  }, [load]);

  // close on a click elsewhere, or Escape
  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", esc); };
  }, [open]);

  async function done(id: number) {
    await api.post(`/alerts/${id}/read`).catch(() => undefined);
    load();
  }
  async function doneNotice(id: number) {
    await api.post(`/notices/${id}/read`).catch(() => undefined);
    load();
  }
  async function doneAll() {
    await Promise.all([
      role === "admin" ? undefined : api.post("/alerts/read-all").catch(() => undefined),
      api.post("/notices/read-all").catch(() => undefined),
    ]);
    load();
  }
  /** From a reminder: ten questions on that exam's topics, straight away. */
  async function practiseFor(a: AlertItem) {
    setBusy(true);
    try {
      await api.post(`/alerts/${a.id}/read`).catch(() => undefined);
      const keys = a.chapter_keys ?? [];
      if (!keys.length) { setOpen(false); router.push("/practice/"); return; }
      const round = await api.post<RoundStart>("/rounds", { chapter_keys: keys, difficulty: "any", qtype: "all", count: 10 });
      setOpen(false);
      router.push(`/practice/play/?round=${round.round_id}`);
    } catch {
      setOpen(false);
      router.push("/practice/");
    } finally { setBusy(false); }
  }
  async function mute(eventId: number, action: MuteAction) {
    setBusy(true);
    await api.post(`/parent/calendar/events/${eventId}/reminders`, { action }).catch(() => undefined);
    setBusy(false);
    load();
  }

  const n = items.filter((x) => !x.read).length + notices.filter((x) => !x.read).length; // the badge counts only what is new
  const total = items.length + notices.length; // the list keeps the last month, read or not
  // one list: what is new first, then the earlier ones, newest first in each
  const merged = [
    ...notices.map((n) => ({ type: "n" as const, n, at: n.created_at, read: n.read })),
    ...items.map((a) => ({ type: "a" as const, a, at: a.created_at, read: a.read })),
  ].sort((x, y) => Number(x.read) - Number(y.read) || y.at.localeCompare(x.at));
  const renderNotice = (a: NoticeItem) => (
                <li key={`n${a.id}`} className={clsx("rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm", a.read && "opacity-60")}>
                  <p className="font-semibold text-slate-900">{a.title}{a.read && <span className="ml-2 text-xs font-normal text-slate-500">read</span>}</p>
                  <p className="mt-0.5 whitespace-pre-line text-slate-700">{a.body}</p>
                  <p className="text-xs text-slate-500">{new Date(a.created_at).toLocaleDateString(undefined, { day: "numeric", month: "short" })}</p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {!a.read && <Button variant="secondary" className="!px-2.5 !py-1 text-xs" onClick={() => doneNotice(a.id)}>Got it</Button>}
                    {role === "child" && a.kind.startsWith("test_") && (
                      <Link href="/study-plan/#tests" onClick={() => { doneNotice(a.id); setOpen(false); }} className="inline-flex items-center rounded-lg bg-indigo-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-indigo-700">
                        Open my tests
                      </Link>
                    )}
                    {role === "parent" && (a.kind === "test_done" || a.kind === "test_overdue") && (
                      <Link href="/parent/study-plans/#tests" onClick={() => { doneNotice(a.id); setOpen(false); }} className="inline-flex items-center rounded-lg bg-indigo-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-indigo-700">
                        See the tests
                      </Link>
                    )}
                    {role === "parent" && a.kind === "treat_asked" && (
                      <Link href="/parent/rewards/" onClick={() => { doneNotice(a.id); setOpen(false); }} className="inline-flex items-center rounded-lg bg-indigo-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-indigo-700">
                        Open Rewards
                      </Link>
                    )}
                    {role === "admin" && a.kind === "report_received" && (
                      <Link href="/admin/reports/" onClick={() => { doneNotice(a.id); setOpen(false); }} className="inline-flex items-center rounded-lg bg-indigo-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-indigo-700">
                        Look at it
                      </Link>
                    )}
                  </div>
                </li>
              );
  const renderAlert = (a: AlertItem) => (
                <li key={a.id} className={clsx("rounded-lg border p-3 text-sm", TONE[a.kind], a.read && "opacity-60")}>
                  <p className="font-semibold text-slate-900"><span aria-hidden className="mr-1.5 text-base">{ICON[a.kind]}</span>{a.title}{a.read && <span className="ml-2 text-xs font-normal text-slate-500">read</span>}</p>
                  <p className="mt-0.5 text-slate-700">{a.body}</p>
                  <p className="text-xs text-slate-500">{new Date(a.created_at).toLocaleDateString(undefined, { day: "numeric", month: "short" })}</p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {role === "child" && !a.read && <Button className="!px-3 !py-1.5 text-xs" disabled={busy} onClick={() => practiseFor(a)}>✨ Practise now</Button>}
                    {!a.read && <Button variant="secondary" className="!px-2.5 !py-1 text-xs" onClick={() => done(a.id)}>Got it</Button>}
                    {role === "parent" && !a.read && (
                      <>
                        <Button variant="secondary" className="!px-2.5 !py-1 text-xs" disabled={busy} onClick={() => mute(a.event_id, "snooze_1")}>Snooze 1 day</Button>
                        <Button variant="secondary" className="!px-2.5 !py-1 text-xs" disabled={busy} onClick={() => mute(a.event_id, "snooze_3")}>3 days</Button>
                        <Button variant="secondary" className="!px-2.5 !py-1 text-xs" disabled={busy} onClick={() => mute(a.event_id, "disable")}>Turn off for this exam</Button>
                      </>
                    )}
                  </div>
                </li>
              );
  return (
    <div ref={box} className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label={n ? `Reminders, ${n} new` : "Reminders, none new"}
        className="relative inline-flex h-9 w-9 items-center justify-center rounded-full text-slate-700 hover:bg-slate-100 focus:outline-none focus:ring-2 focus:ring-indigo-500"
      >
        <Bell className="h-5 w-5" aria-hidden />
        {n > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-600 px-1 text-[10px] font-semibold leading-none text-white">
            {n > 9 ? "9+" : n}
          </span>
        )}
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Reminders"
          className="fixed inset-x-3 top-16 z-30 max-h-[80vh] overflow-y-auto rounded-xl border border-slate-200 bg-white p-3 shadow-lg sm:absolute sm:inset-x-auto sm:right-0 sm:top-auto sm:mt-2 sm:w-96"
        >
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <h2 className="text-sm font-semibold text-slate-900">Reminders and updates</h2>
            <span className="text-xs text-slate-500">last 30 days</span>
            <button type="button" onClick={() => setOpen(false)} className="ml-auto rounded-lg px-2 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100 sm:hidden">Close</button>
            {n > 1 && <Button variant="ghost" className="!px-2 !py-1 text-xs sm:ml-auto" onClick={doneAll}>Mark all as read</Button>}
          </div>
          {total === 0 ? (
            <p className="px-1 py-6 text-center text-sm text-slate-500">No reminders in the last 30 days.</p>
          ) : (
            <ul className="space-y-2 sm:max-h-[60vh] sm:overflow-y-auto">
              {merged.map((e) => (e.type === "n" ? renderNotice(e.n) : renderAlert(e.a)))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
