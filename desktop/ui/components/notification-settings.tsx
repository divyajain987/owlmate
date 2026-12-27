"use client";

import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { NotifySettings } from "@/lib/types";
import { Alert, Button, Card, Loading } from "./ui";

/** Where a parent chooses how exam reminders reach them, and can send themselves a test. */
export function NotificationSettings() {
  const [s, setS] = useState<NotifySettings | null>(null);
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState(true);
  const [wa, setWa] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [fieldError, setFieldError] = useState("");
  const [note, setNote] = useState("");
  const [test, setTest] = useState<Record<string, string> | null>(null);

  useEffect(() => {
    api.get<NotifySettings>("/parent/notifications").then((r) => {
      setS(r); setPhone(r.phone ?? ""); setEmail(r.notify_email); setWa(r.notify_whatsapp);
    }).catch((e) => setError(e.message));
  }, []);

  async function save() {
    setBusy(true); setError(""); setFieldError(""); setNote(""); setTest(null);
    try {
      const r = await api.patch<NotifySettings>("/parent/notifications", { phone: phone.trim() || null, notify_email: email, notify_whatsapp: wa });
      setS(r); setPhone(r.phone ?? ""); setNote("Saved.");
    } catch (e) {
      if (e instanceof ApiError && e.fields.phone) setFieldError(e.fields.phone);
      else setError(e instanceof Error ? e.message : "Couldn't save that.");
    } finally {
      setBusy(false);
    }
  }

  async function sendTest() {
    setBusy(true); setError(""); setNote("");
    try { setTest(await api.post<Record<string, string>>("/parent/notifications/test")); }
    catch (e) { setError(e instanceof Error ? e.message : "Couldn't send that."); }
    finally { setBusy(false); }
  }

  if (!s) return error ? <Alert tone="error">{error}</Alert> : <Loading />;
  const label = (v: string) => (v === "sent" ? "sent" : v === "off" ? "off" : v);

  return (
    <Card className="max-w-xl">
      <p className="text-sm text-slate-600">
        Before an exam, and when your child hasn&apos;t practised enough, you get a reminder in the app and by the ways you choose
        here. Your child sees the reminder in the app (children have no email or phone of their own).
      </p>
      <div className="mt-4 space-y-3">
        <label className="flex items-start gap-2 text-sm text-slate-900">
          <input type="checkbox" className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600" checked={email} onChange={(e) => setEmail(e.target.checked)} />
          <span>Email me at the address I log in with
            {!s.email_configured && <span className="block text-xs text-amber-700">Email isn&apos;t set up on this computer yet, so nothing can be sent.</span>}
          </span>
        </label>
        <label className="flex items-start gap-2 text-sm text-slate-900">
          <input type="checkbox" className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600" checked={wa} onChange={(e) => setWa(e.target.checked)} />
          <span>Message me on WhatsApp
            {!s.whatsapp_configured && <span className="block text-xs text-amber-700">WhatsApp isn&apos;t set up on this computer yet (see desktop/README.md, “Reminders”).</span>}
          </span>
        </label>
        <div>
          <label htmlFor="wa-phone" className="mb-1 block text-sm font-medium text-slate-800">WhatsApp number</label>
          <input id="wa-phone" inputMode="tel" autoComplete="tel" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+919876543210"
            className="block w-full max-w-xs rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30" />
          {fieldError && <p className="mt-1 text-xs text-rose-700">{fieldError}</p>}
          <p className="mt-1 text-xs text-slate-500">With the country code. It is only used to send you these reminders.</p>
        </div>
      </div>

      {s.links_only_work_on_this_computer && (
        <Alert tone="info" className="mt-4">
          The snooze and turn-off links in reminders open this app at <strong>{s.public_url}</strong>, which only works on this computer. To use them from a phone, see
          “Reminders” in desktop/README.md.
        </Alert>
      )}
      {error && <Alert tone="error" className="mt-4">{error}</Alert>}
      {note && <Alert tone="success" className="mt-4">{note}</Alert>}
      {test && (
        <Alert tone={Object.values(test).some((v) => v.startsWith("failed")) ? "error" : "success"} className="mt-4">
          <p>Test message: email {label(test.email)}, WhatsApp {label(test.whatsapp)}.</p>
        </Alert>
      )}
      <div className="mt-4 flex flex-wrap gap-2">
        <Button onClick={save} loading={busy}>Save</Button>
        <Button variant="secondary" onClick={sendTest} disabled={busy}>Send me a test</Button>
      </div>
    </Card>
  );
}
