"use client";

import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Download, KeyRound, Upload } from "lucide-react";
import { api } from "@/lib/api";
import type { Assignment, TestResult } from "@/lib/types";
import { Alert, Badge, Button, Card, SectionTitle } from "@/components/ui";

/** The practice tests a parent has given the student: when each is due, a PDF to print, and a button to say it is done. */
export function MyTests() {
  const [rows, setRows] = useState<Assignment[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<"todo" | "key">("todo");
  const load = useCallback(() => api.get<Assignment[]>("/tests").then(setRows).catch((e) => setError(e.message)), []);
  useEffect(() => { load(); }, [load]);

  async function done(id: number) {
    setBusy(true); setError("");
    try { await api.post(`/tests/${id}/done`); await load(); } catch (e) { setError(e instanceof Error ? e.message : "Couldn't save that."); } finally { setBusy(false); }
  }

  async function handIn(id: number, files: FileList | null) {
    if (!files || files.length === 0) return;
    setBusy(true); setError("");
    try {
      const fd = new FormData();
      Array.from(files).forEach((f) => fd.append("files", f));
      await api.upload(`/tests/${id}/submit`, fd);
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Couldn't add those pages."); } finally { setBusy(false); }
  }

  if (!rows || rows.length === 0) return null;
  const todo = rows.filter((r) => r.status === "assigned");
  const handedIn = rows.filter((r) => r.submission);
  return (
    <section id="tests" aria-label="Practice tests to complete">
      <SectionTitle hint={todo.length ? `${todo.length} to do` : "All done"}>Practice tests to complete</SectionTitle>
      {error && <Alert tone="error" className="mb-3">{error}</Alert>}
      <div className="mb-3 flex gap-2" role="tablist" aria-label="Practice tests">
        {([["todo", "My tests"], ["key", `Answer Key${handedIn.length ? ` (${handedIn.length})` : ""}`]] as const).map(([id, label]) => (
          <button key={id} role="tab" aria-selected={tab === id} onClick={() => setTab(id)}
            className={"rounded-full px-3 py-1 text-sm font-medium " + (tab === id ? "bg-indigo-600 text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200")}>{label}</button>
        ))}
      </div>
      {tab === "key" ? <AnswerKeys rows={handedIn} /> : (
      <ul className="space-y-3">
        {rows.map((a) => (
          <li key={a.id}>
            <Card className={a.status === "done" ? "opacity-70" : a.overdue ? "border-rose-300 bg-rose-50/40" : "border-indigo-200"}>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="font-semibold text-slate-900">{a.title}</p>
                  <p className="text-sm text-slate-600">{a.subject_name} · {a.total_marks} marks</p>
                  <p className="mt-1 text-sm text-slate-800">
                    {a.status === "done" ? <>Done {a.done_at?.slice(0, 10)}</> : <>Finish by <strong>{a.due_label}</strong></>}
                  </p>
                  {a.note && <p className="mt-1 text-sm text-slate-600">&ldquo;{a.note}&rdquo;</p>}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={a.status === "done" ? "emerald" : a.overdue ? "rose" : "amber"}>{a.status === "done" ? "Done" : a.overdue ? "Overdue" : "To do"}</Badge>
                  <a className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-semibold text-slate-800 hover:bg-slate-50" href={`/api/tests/${a.id}/pdf`}>
                    <Download className="h-4 w-4" aria-hidden /> Get the test (PDF)
                  </a>
                  {!a.submission && (
                    <label className="inline-flex cursor-pointer items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-indigo-700">
                      <Upload className="h-4 w-4" aria-hidden /> Hand in my answers
                      <input type="file" multiple accept="image/*,application/pdf" capture="environment" className="sr-only" disabled={busy}
                        onChange={(e) => { handIn(a.id, e.target.files); e.target.value = ""; }} />
                    </label>
                  )}
                  {a.status === "assigned" && !a.submission && (
                    <Button variant="secondary" disabled={busy} onClick={() => done(a.id)}><CheckCircle2 className="h-4 w-4" aria-hidden /> I&apos;ve finished it</Button>
                  )}
                  {a.submission === "submitted" && <Badge tone="amber">Waiting to be marked</Badge>}
                  {a.submission === "marked" && <Badge tone="emerald">Marked: {a.awarded} / {a.total_marks}</Badge>}
                </div>
              </div>
            </Card>
          </li>
        ))}
      </ul>
      )}
    </section>
  );
}

/** Tests whose answers have been handed in: the answer key, and the result once a parent has marked it. */
function AnswerKeys({ rows }: { rows: Assignment[] }) {
  const [open, setOpen] = useState<number | null>(null);
  const [result, setResult] = useState<TestResult | null>(null);
  async function show(id: number) {
    if (open === id) { setOpen(null); return; }
    setOpen(id); setResult(null);
    try { setResult(await api.get<TestResult>(`/tests/${id}/result`)); } catch { setResult(null); }
  }
  if (rows.length === 0) return <p className="rounded-xl border border-dashed border-slate-300 bg-white p-4 text-sm text-slate-600">The answer key for a test opens here once you have handed in your handwritten answers.</p>;
  return (
    <ul className="space-y-3">
      {rows.map((a) => (
        <li key={a.id}>
          <Card>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div><p className="font-semibold text-slate-900">{a.title}</p>
                <p className="text-sm text-slate-600">{a.subject_name} · {a.total_marks} marks · {a.submission === "marked" ? `You scored ${a.awarded} / ${a.total_marks}` : "Your parent will mark it"}</p></div>
              <div className="flex flex-wrap gap-2">
                <a className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-indigo-700" href={`/api/tests/${a.id}/answer-key`}>
                  <KeyRound className="h-4 w-4" aria-hidden /> Answer key (PDF)</a>
                {a.submission === "marked" && <Button variant="secondary" onClick={() => show(a.id)}>{open === a.id ? "Hide my result" : "See my result"}</Button>}
              </div>
            </div>
            {open === a.id && result && (
              <div className="mt-3 grid gap-3 border-t border-slate-100 pt-3 sm:grid-cols-2">
                <div><p className="text-sm font-semibold text-emerald-800">Going well</p>
                  {result.strong.length ? <ul className="mt-1 space-y-0.5 text-sm text-slate-700">{result.strong.map((t) => <li key={t.sub_topic}>{t.sub_topic}: {t.awarded} / {t.max_marks}</li>)}</ul> : <p className="text-sm text-slate-500">Nothing at 80% or more yet.</p>}</div>
                <div><p className="text-sm font-semibold text-rose-800">Practise these</p>
                  {result.weak.length ? <ul className="mt-1 space-y-0.5 text-sm text-slate-700">{result.weak.map((t) => <li key={t.sub_topic}>{t.sub_topic}: {t.awarded} / {t.max_marks}</li>)}</ul> : <p className="text-sm text-slate-500">No weak topics in this test.</p>}</div>
              </div>
            )}
          </Card>
        </li>
      ))}
    </ul>
  );
}
