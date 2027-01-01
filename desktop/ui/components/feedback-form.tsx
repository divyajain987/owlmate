"use client";

import { useCallback, useEffect, useState } from "react";
import clsx from "clsx";
import { api, ApiError } from "@/lib/api";
import type { FeedbackItem } from "@/lib/types";
import { Alert, Badge, Button, Card, SectionTitle } from "@/components/ui";

const KINDS: { kind: FeedbackItem["kind"]; label: string; hint: string }[] = [
  { kind: "problem", label: "Something is wrong", hint: "A page that doesn't work, a mistake, something confusing." },
  { kind: "idea", label: "An idea or a request", hint: "Something you would like OwlMate to do." },
  { kind: "content", label: "Questions or papers", hint: "Missing chapters, a subject, a school's papers." },
  { kind: "question", label: "A question", hint: "Something you want to ask the person who runs OwlMate." },
  { kind: "praise", label: "Something that works well", hint: "Tell us what you like, so we keep it." },
];
const STATUS_TONE = { new: "slate", seen: "indigo", done: "emerald" } as const;
const STATUS_TEXT = { new: "Sent", seen: "Read", done: "Done" } as const;

/** Send feedback about the app to the owner, and see what you sent before and any reply. For a parent or a child. */
export function FeedbackForm({ child = false }: { child?: boolean }) {
  const [kind, setKind] = useState<FeedbackItem["kind"]>("idea");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sent, setSent] = useState(false);
  const [list, setList] = useState<FeedbackItem[] | null>(null);

  const load = useCallback(() => api.get<FeedbackItem[]>("/feedback").then(setList).catch(() => setList([])), []);
  useEffect(() => { load(); }, [load]);

  async function submit(ev: React.FormEvent) {
    ev.preventDefault();
    setBusy(true); setError(""); setSent(false);
    try {
      // where you were and what you use, so a problem is easier to find (no personal details)
      let page = "";
      try { page = document.referrer ? new URL(document.referrer).pathname : ""; } catch { /* no referrer */ }
      await api.post("/feedback", { kind, text, page, device: navigator.userAgent.slice(0, 190) });
      setText(""); setSent(true); load();
    } catch (e) {
      setError(e instanceof ApiError || e instanceof Error ? e.message : "Couldn't send that. Please try again.");
    } finally { setBusy(false); }
  }

  const current = KINDS.find((k) => k.kind === kind)!;
  return (
    <>
      <Card>
        <form onSubmit={submit} noValidate>
          <p className="text-sm font-medium text-slate-900">{child ? "What do you want to tell us?" : "What would you like to tell us?"}</p>
          <div role="radiogroup" aria-label="Kind of feedback" className="mt-2 flex flex-wrap gap-2">
            {KINDS.map((k) => (
              <button key={k.kind} type="button" role="radio" aria-checked={kind === k.kind} onClick={() => setKind(k.kind)}
                className={clsx("rounded-lg border-2 px-3 py-1.5 text-sm font-semibold", kind === k.kind ? "border-indigo-600 bg-indigo-600 text-white" : "border-slate-200 bg-white text-slate-800 hover:border-slate-300")}>
                {k.label}
              </button>
            ))}
          </div>
          <p className="mt-2 text-xs text-slate-600">{current.hint}</p>
          <label htmlFor="feedback-text" className="mt-4 block text-sm font-medium text-slate-900">Your message</label>
          <textarea id="feedback-text" value={text} onChange={(e) => setText(e.target.value)} rows={6} maxLength={2000}
            placeholder={child ? "Write it in your own words." : "Please say what you were doing, and what you expected to happen."}
            className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30" />
          <p className="mt-1 text-xs text-slate-500">{text.length} / 2000. We also note which page you came from and your browser, to help find a problem. Please don&apos;t write passwords or other children&apos;s names.</p>
          {error && <Alert tone="error" className="mt-3">{error}</Alert>}
          {sent && <Alert tone="success" className="mt-3">Thank you, that has been sent. You can see it below, with any reply.</Alert>}
          <Button type="submit" loading={busy} disabled={text.trim().length < 5} className="mt-4">Send</Button>
        </form>
      </Card>

      <SectionTitle hint="Anything you sent before, and what we said.">What you sent</SectionTitle>
      {list === null ? null : list.length === 0 ? (
        <p className="text-sm text-slate-600">Nothing yet.</p>
      ) : (
        <ul className="space-y-3">
          {list.map((f) => (
            <li key={f.id}>
              <Card>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone="indigo">{f.kind_name}</Badge>
                  <Badge tone={STATUS_TONE[f.status]}>{STATUS_TEXT[f.status]}</Badge>
                  <span className="text-xs text-slate-500">{new Date(f.created_at).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}</span>
                </div>
                <p className="mt-2 whitespace-pre-wrap text-sm text-slate-800">{f.text}</p>
                {f.reply && (
                  <p className="mt-3 rounded-lg bg-indigo-50 px-3 py-2 text-sm text-slate-800"><span className="font-semibold">Reply: </span>{f.reply}</p>
                )}
              </Card>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
