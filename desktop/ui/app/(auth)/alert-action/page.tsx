"use client";

import { useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { dayLabel } from "@/lib/format";
import type { LinkInfo, MuteAction } from "@/lib/types";
import { Alert, Button, Card, Loading } from "@/components/ui";

/** Where the link in a reminder email or WhatsApp message lands. No login: the link itself is the key. */
export default function AlertActionPage() {
  const token = useSearchParams().get("t") ?? "";
  const [info, setInfo] = useState<LinkInfo | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState("");

  useEffect(() => {
    if (!token) { setError("This link is incomplete. Open the latest reminder and use the link in it."); return; }
    api.get<LinkInfo>(`/alert-action/${encodeURIComponent(token)}`).then(setInfo).catch((e) => setError(e.message));
  }, [token]);

  async function act(action: MuteAction, message: string) {
    setBusy(true);
    setError("");
    setDone("");
    try {
      setInfo(await api.post<LinkInfo>(`/alert-action/${encodeURIComponent(token)}`, { action }));
      setDone(message);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't change that.");
    } finally {
      setBusy(false);
    }
  }

  if (error && !info) return <Alert tone="error">{error}</Alert>;
  if (!info) return <Loading />;

  const when = info.start_date === info.end_date ? dayLabel(info.start_date) : `${dayLabel(info.start_date)} to ${dayLabel(info.end_date)}`;
  const status =
    info.state === "on" ? "Reminders are on." : info.state === "snoozed" ? `Reminders are snoozed until ${dayLabel(info.snoozed_until!)}.` : "Reminders are turned off until the exam is over.";

  return (
    <Card>
      <h1 className="text-xl font-semibold text-slate-900">Reminders for {info.title}</h1>
      <p className="mt-1 text-sm text-slate-600">
        {info.subject_name ? `${info.subject_name} · ` : ""}{when}{info.children.length ? ` · ${info.children.join(", ")}` : ""}
      </p>
      {info.expired ? (
        <Alert tone="info" className="mt-4">This exam is over, so its reminders have already stopped.</Alert>
      ) : (
        <>
          <p className="mt-4 text-sm font-medium text-slate-800">{status}</p>
          {done && <Alert tone="success" className="mt-3">{done}</Alert>}
          {error && <Alert tone="error" className="mt-3">{error}</Alert>}
          <div className="mt-4 flex flex-wrap gap-2">
            {info.state === "on" ? (
              <>
                <Button variant="secondary" disabled={busy} onClick={() => act("snooze_1", "Snoozed for a day.")}>Snooze 1 day</Button>
                <Button variant="secondary" disabled={busy} onClick={() => act("snooze_3", "Snoozed for 3 days.")}>Snooze 3 days</Button>
                <Button variant="secondary" disabled={busy} onClick={() => act("snooze_7", "Snoozed for a week.")}>Snooze a week</Button>
                <Button variant="danger" disabled={busy} onClick={() => act("disable", "Reminders are off until the exam is over.")}>Turn off</Button>
              </>
            ) : (
              <Button disabled={busy} onClick={() => act("enable", "Reminders are back on.")}>Turn reminders back on</Button>
            )}
          </div>
          <p className="mt-4 text-xs text-slate-500">Snoozing or turning off covers the app, email and WhatsApp for this exam, for you and your child.</p>
        </>
      )}
    </Card>
  );
}
