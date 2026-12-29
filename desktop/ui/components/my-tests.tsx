"use client";

import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Download } from "lucide-react";
import { api } from "@/lib/api";
import type { Assignment } from "@/lib/types";
import { Alert, Badge, Button, Card, SectionTitle } from "@/components/ui";

/** The practice tests a parent has given the student: when each is due, a PDF to print, and a button to say it is done. */
export function MyTests() {
  const [rows, setRows] = useState<Assignment[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const load = useCallback(() => api.get<Assignment[]>("/tests").then(setRows).catch((e) => setError(e.message)), []);
  useEffect(() => { load(); }, [load]);

  async function done(id: number) {
    setBusy(true); setError("");
    try { await api.post(`/tests/${id}/done`); await load(); } catch (e) { setError(e instanceof Error ? e.message : "Couldn't save that."); } finally { setBusy(false); }
  }

  if (!rows || rows.length === 0) return null;
  const todo = rows.filter((r) => r.status === "assigned");
  return (
    <section id="tests" aria-label="Practice tests to complete">
      <SectionTitle hint={todo.length ? `${todo.length} to do` : "All done"}>Practice tests to complete</SectionTitle>
      {error && <Alert tone="error" className="mb-3">{error}</Alert>}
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
                  {a.status === "assigned" && (
                    <Button disabled={busy} onClick={() => done(a.id)}><CheckCircle2 className="h-4 w-4" aria-hidden /> I&apos;ve finished it</Button>
                  )}
                </div>
              </div>
            </Card>
          </li>
        ))}
      </ul>
    </section>
  );
}
