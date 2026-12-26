"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import clsx from "clsx";
import { api } from "@/lib/api";
import { dayLabel, longDate, optionText } from "@/lib/format";
import type { Report } from "@/lib/types";
import { Alert, Badge, Button, Card, EmptyState, Loading, PageHeader } from "@/components/ui";

type Tab = "open" | "accepted" | "rejected" | "earlier";
const TABS: { id: Tab; label: string }[] = [
  { id: "open", label: "To look at" }, { id: "accepted", label: "Accepted" }, { id: "rejected", label: "Rejected" }, { id: "earlier", label: "Earlier" },
];

export default function ReportsPage() {
  const [tab, setTab] = useState<Tab>("open");
  const [items, setItems] = useState<Report[] | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(() => {
    setItems(null);
    api.get<Report[]>(`/admin/reports?status=${tab}`).then(setItems).catch((e) => setError(e.message));
  }, [tab]);
  useEffect(() => { load(); }, [load]);

  return (
    <>
      <PageHeader
        title="What students said about questions"
        description="A student marks a question as incorrect or out of their syllabus. You see who they are and what they had chosen, then accept or reject the report. Accepting takes the question out of practice, and the student is told either way."
      />
      <div role="tablist" aria-label="Reports" className="mb-4 inline-flex flex-wrap rounded-lg bg-slate-100 p-1">
        {TABS.map((t) => (
          <button
            key={t.id} role="tab" aria-selected={tab === t.id} onClick={() => { setTab(t.id); setNotice(""); }}
            className={clsx("rounded-md px-4 py-1.5 text-sm font-medium", tab === t.id ? "bg-white text-slate-900 shadow-sm" : "text-slate-600 hover:text-slate-900")}
          >
            {t.label}
          </button>
        ))}
      </div>
      {notice && <Alert tone="success" className="mb-4">{notice}</Alert>}
      {error && <Alert tone="error" className="mb-4">{error}</Alert>}
      {!items ? <Loading /> : items.length === 0 ? (
        <EmptyState title={tab === "open" ? "Nothing waiting" : "Nothing here yet"}>
          {tab === "open" ? "When a student marks a question as incorrect or not in the syllabus, it shows up here." : "Reports you have decided show up here."}
        </EmptyState>
      ) : (
        <ul className="space-y-3">
          {items.map((r) => <ReportCard key={r.id} r={r} onDone={(m) => { setNotice(m); setError(""); load(); }} onError={setError} />)}
        </ul>
      )}
    </>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[8.5rem_1fr] gap-2 py-1.5 text-sm">
      <dt className="text-slate-500">{label}</dt>
      <dd className="min-w-0 text-slate-900">{children}</dd>
    </div>
  );
}

function ReportCard({ r, onDone, onError }: { r: Report; onDone: (message: string) => void; onError: (m: string) => void }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const q = r.question;
  const c = r.context;

  async function decide(decision: "accepted" | "rejected") {
    setBusy(true);
    try {
      await api.post(`/admin/reports/${r.id}/decide`, { decision, note });
      onDone(decision === "accepted"
        ? "Accepted. The question is out of practice until you correct it, and the student has been told."
        : "Rejected. The question stays, and the student has been told.");
    } catch (e) {
      onError(e instanceof Error ? e.message : "Couldn't save that.");
      setBusy(false);
    }
  }

  async function release() {
    setBusy(true);
    try {
      await api.post(`/admin/withheld/${encodeURIComponent(q!.id)}/release`);
      onDone("Put back in practice.");
    } catch (e) {
      onError(e instanceof Error ? e.message : "Couldn't do that.");
      setBusy(false);
    }
  }

  const tone = r.decision === "accepted" ? "emerald" : r.decision === "rejected" ? "slate" : r.kind === "incorrect" ? "rose" : "amber";

  return (
    <li>
      <Card>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={r.kind === "incorrect" ? "rose" : "amber"}>{r.kind === "incorrect" ? "Looks incorrect" : "Not in syllabus"}</Badge>
          {r.decision && <Badge tone={tone}>{r.decision === "accepted" ? "Accepted" : "Rejected"}</Badge>}
          {r.status === "resolved" && !r.decision && <Badge>Dealt with earlier</Badge>}
          {r.open_for_question > 1 && r.status === "open" && <Badge tone="indigo">{r.open_for_question} open reports on this question</Badge>}
          {r.changed_since && <Badge tone="emerald">Question edited since this was reported</Badge>}
          <span className="ml-auto text-xs text-slate-500">{longDate(r.created_at)}</span>
        </div>

        <h3 className="mt-3 text-sm font-semibold text-slate-900">What the student said</h3>
        {r.text ? (
          <blockquote className="mt-1 whitespace-pre-wrap border-l-4 border-rose-200 pl-3 text-sm text-slate-900">{r.text}</blockquote>
        ) : (
          <p className="mt-1 text-sm text-slate-600">They marked the question as not in their syllabus and added no words.</p>
        )}

        {c ? (
          <dl className="mt-4 divide-y divide-slate-100 rounded-lg border border-slate-200 px-3">
            <Row label="Student">{c.student.first_name} {c.student.last_name}</Row>
            <Row label="Grade">Grade {c.student.grade}{c.student.section ? `, section ${c.student.section}` : ""}</Row>
            <Row label="School">{c.student.school}</Row>
            <Row label="Board">{c.student.board_name}</Row>
            <Row label="Subject">{c.question.subject_name}</Row>
            <Row label="Chapter and topic">Chapter {c.question.chapter_no}{c.question.chapter_title ? `: ${c.question.chapter_title}` : ""} · {c.question.sub_topic}</Row>
            <Row label="Question level"><span className="capitalize">{c.question.difficulty}</span></Row>
            {c.practice ? (
              <>
                <Row label="What they chose">{c.practice.kind}. Difficulty chosen: <span className="capitalize">{c.practice.difficulty_selected === "any" ? "Any" : c.practice.difficulty_selected}</span>
                  {c.practice.count_selected ? `, ${c.practice.count_selected} questions` : ""}</Row>
                <Row label="Topics chosen">{c.practice.topics_selected.join(", ") || "–"}</Row>
                {c.practice.answer_given && (
                  <Row label="Their answer">{q ? optionText(q.options, c.practice.answer_given) : c.practice.answer_given} {c.practice.answer_was_right ? "(right)" : "(wrong)"}</Row>
                )}
              </>
            ) : (
              <Row label="What they chose"><span className="text-slate-500">Not recorded (they marked it from somewhere else)</span></Row>
            )}
            <Row label="Exam syllabus">
              {c.exams.length === 0 ? <span className="text-slate-500">No upcoming exam covers this chapter</span> : (
                <ul className="space-y-0.5">
                  {c.exams.map((e, i) => <li key={i}><strong>{e.title}</strong> on {dayLabel(e.start_date)}{e.syllabus ? `: ${e.syllabus}` : ""}</li>)}
                </ul>
              )}
            </Row>
          </dl>
        ) : (
          <p className="mt-3 text-sm text-slate-500">
            {r.reporter ? `${r.reporter.first_name}, Grade ${r.reporter.grade}. ` : ""}This report is from before the full details were saved.
          </p>
        )}

        {q ? (
          <div className="mt-4 rounded-lg bg-slate-50 p-3 text-sm">
            <p className="text-xs text-slate-500"><span className="font-mono">{q.id}</span></p>
            <p className="mt-1 font-medium text-slate-900">{q.stem}</p>
            <ul className="mt-2 space-y-0.5">
              {q.options.map((o) => (
                <li key={o.key} className={o.key === q.correct_answer ? "font-semibold text-emerald-800" : "text-slate-700"}>
                  {o.key}. {o.text}{o.key === q.correct_answer ? "  ✔" : ""}
                </li>
              ))}
            </ul>
            <p className="mt-2 text-slate-600">Answer in the bank: <strong>{optionText(q.options, q.correct_answer)}</strong>. {q.explanation}</p>
            {q.chapter_key && (
              <Link className="mt-2 inline-block text-indigo-700 hover:underline" href={`/admin/review/chapter/?key=${q.chapter_key}`}>Open this chapter in review</Link>
            )}
          </div>
        ) : (
          <p className="mt-3 text-sm text-slate-500">This question is no longer in the question bank.</p>
        )}

        {r.status === "open" ? (
          <div className="mt-4">
            <label htmlFor={`note-${r.id}`} className="block text-sm font-medium text-slate-800">Note to the student (optional)</label>
            <textarea
              id={`note-${r.id}`} value={note} onChange={(e) => setNote(e.target.value)} rows={2} maxLength={1000}
              className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30"
              placeholder="For example: it is in the book, on page 12"
            />
            <p className="mt-2 text-xs text-slate-600">
              <strong>Accept</strong> if the student is right: the question comes out of practice until you correct it (editing its text puts it back).
              <strong> Reject</strong> if it is fine: it stays. Either way the student is told.
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button onClick={() => decide("accepted")} loading={busy}>Accept the report</Button>
              <Button variant="secondary" onClick={() => decide("rejected")} disabled={busy}>Reject the report</Button>
            </div>
          </div>
        ) : (
          <div className="mt-4 text-sm text-slate-600">
            {r.action && <p>What happened: {r.action}</p>}
            {r.owner_note && <p className="mt-1">Your note: “{r.owner_note}”</p>}
            {r.resolved_at && <p className="mt-1 text-xs text-slate-500">Decided {longDate(r.resolved_at)}</p>}
            {r.withheld && <Button className="mt-3" variant="secondary" onClick={release} loading={busy}>Put the question back in practice</Button>}
          </div>
        )}
      </Card>
    </li>
  );
}
