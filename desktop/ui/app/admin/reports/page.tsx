"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import clsx from "clsx";
import { api } from "@/lib/api";
import { longDate, optionText } from "@/lib/format";
import type { Report } from "@/lib/types";
import { Alert, Badge, Button, Card, EmptyState, Loading, PageHeader } from "@/components/ui";

type Status = "open" | "resolved";

export default function ReportsPage() {
  const [status, setStatus] = useState<Status>("open");
  const [items, setItems] = useState<Report[] | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    setItems(null);
    api.get<Report[]>(`/admin/reports?status=${status}`).then(setItems).catch((e) => setError(e.message));
  }, [status]);
  useEffect(() => { load(); }, [load]);

  return (
    <>
      <PageHeader
        title="What students said about questions"
        description="A report says a question or its answer looks wrong. A “not in syllabus” note says it isn't taught. Fix the question in its file, then mark the report as dealt with."
      />
      <div role="tablist" aria-label="Reports" className="mb-4 inline-flex rounded-lg bg-slate-100 p-1">
        {(["open", "resolved"] as Status[]).map((s) => (
          <button
            key={s} role="tab" aria-selected={status === s} onClick={() => setStatus(s)}
            className={clsx("rounded-md px-4 py-1.5 text-sm font-medium", status === s ? "bg-white text-slate-900 shadow-sm" : "text-slate-600 hover:text-slate-900")}
          >
            {s === "open" ? "To look at" : "Dealt with"}
          </button>
        ))}
      </div>
      {error && <Alert tone="error" className="mb-4">{error}</Alert>}
      {!items ? <Loading /> : items.length === 0 ? (
        <EmptyState title={status === "open" ? "Nothing waiting" : "Nothing dealt with yet"}>
          {status === "open" ? "When a student marks a question as incorrect or not in the syllabus, it shows up here." : "Reports you mark as dealt with are kept here."}
        </EmptyState>
      ) : (
        <ul className="space-y-3">
          {items.map((r) => <ReportCard key={r.id} r={r} onDone={load} />)}
        </ul>
      )}
    </>
  );
}

function ReportCard({ r, onDone }: { r: Report; onDone: () => void }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const q = r.question;

  async function resolve() {
    setBusy(true);
    setError("");
    try {
      await api.post(`/admin/reports/${r.id}/resolve`, { note });
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't save that.");
      setBusy(false);
    }
  }

  return (
    <li>
      <Card>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={r.kind === "incorrect" ? "rose" : "amber"}>{r.kind === "incorrect" ? "Looks incorrect" : "Not in syllabus"}</Badge>
          {r.open_for_question > 1 && <Badge tone="indigo">{r.open_for_question} open reports on this question</Badge>}
          {r.changed_since && <Badge tone="emerald">Question edited since this was reported</Badge>}
          <span className="ml-auto text-xs text-slate-500">
            {r.reporter ? `${r.reporter.first_name}, Grade ${r.reporter.grade}` : "A student"} · {longDate(r.created_at)}
          </span>
        </div>

        {r.text ? (
          <blockquote className="mt-3 whitespace-pre-wrap border-l-4 border-rose-200 pl-3 text-sm text-slate-900">{r.text}</blockquote>
        ) : (
          <p className="mt-3 text-sm text-slate-600">The student marked this as not in their syllabus (no words added).</p>
        )}

        {q ? (
          <div className="mt-4 rounded-lg bg-slate-50 p-3 text-sm">
            <p className="text-xs text-slate-500">
              {q.subject_name} · chapter {q.chapter_no}{q.chapter_title ? `: ${q.chapter_title}` : ""} · {q.sub_topic} · {q.difficulty} ·{" "}
              <span className="font-mono">{q.id}</span>
            </p>
            <p className="mt-1 font-medium text-slate-900">{q.stem}</p>
            <ul className="mt-2 space-y-0.5">
              {q.options.map((o) => (
                <li key={o.key} className={o.key === q.correct_answer ? "font-semibold text-emerald-800" : "text-slate-700"}>
                  {o.key}. {o.text}{o.key === q.correct_answer ? "  ✔" : ""}
                </li>
              ))}
            </ul>
            <p className="mt-2 text-slate-600">Answer given in the bank: <strong>{optionText(q.options, q.correct_answer)}</strong>. {q.explanation}</p>
            {q.chapter_key && (
              <Link className="mt-2 inline-block text-indigo-700 hover:underline" href={`/admin/review/chapter/?key=${q.chapter_key}`}>
                Open this chapter in review
              </Link>
            )}
          </div>
        ) : (
          <p className="mt-3 text-sm text-slate-500">This question is no longer in the question bank.</p>
        )}

        {r.status === "open" ? (
          <div className="mt-4">
            <label htmlFor={`note-${r.id}`} className="block text-sm font-medium text-slate-800">Note for yourself (optional)</label>
            <textarea
              id={`note-${r.id}`} value={note} onChange={(e) => setNote(e.target.value)} rows={2} maxLength={1000}
              className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30"
              placeholder="For example: corrected the answer key in maths/ch05.json"
            />
            {error && <Alert tone="error" className="mt-2">{error}</Alert>}
            <Button className="mt-3" onClick={resolve} loading={busy}>Mark as dealt with</Button>
          </div>
        ) : (
          <p className="mt-3 text-xs text-slate-500">Dealt with {longDate(r.resolved_at)}{r.owner_note ? `: ${r.owner_note}` : ""}</p>
        )}
      </Card>
    </li>
  );
}
