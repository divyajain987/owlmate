"use client";

import { useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import clsx from "clsx";
import { CheckCircle2 } from "lucide-react";
import { api } from "@/lib/api";
import type { DraftQuestion, Chapter } from "@/lib/types";
import { Alert, Badge, Button, Card, Loading, PageHeader } from "@/components/ui";

interface Detail { chapter: Chapter; questions: DraftQuestion[] }
type Filter = "pending" | "bulk" | "all";

export default function ReviewChapterPage() {
  const key = useSearchParams().get("key") ?? "";
  const [d, setD] = useState<Detail | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("pending");

  useEffect(() => {
    if (!key) { setError("No chapter chosen."); return; }
    api.get<Detail>(`/admin/review/chapters/${encodeURIComponent(key)}`).then(setD).catch((e) => setError(e.message));
  }, [key]);

  async function decide(q: DraftQuestion, decision: "approve" | "reject" | "reset") {
    setBusy(q.id);
    setError("");
    try {
      const updated = await api.post<DraftQuestion>(`/admin/review/questions/${q.id}`, { decision });
      setD((cur) => cur && { ...cur, questions: cur.questions.map((x) => (x.id === q.id ? updated : x)) });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't save that.");
    } finally {
      setBusy(null);
    }
  }

  async function approveRest() {
    if (!d) return;
    setBusy("all");
    setError("");
    try {
      await api.post(`/admin/review/chapters/${encodeURIComponent(key)}/approve-pending`);
      setD(await api.get<Detail>(`/admin/review/chapters/${encodeURIComponent(key)}`));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't save that.");
    } finally {
      setBusy(null);
    }
  }

  if (error && !d) return <Alert tone="error">{error}</Alert>;
  if (!d) return <Loading />;

  const pending = d.questions.filter((q) => q.status === "pending").length;
  const inBulk = d.questions.filter((q) => q.approved_in_bulk).length;
  const shown = filter === "all" ? d.questions
    : filter === "bulk" ? d.questions.filter((q) => q.approved_in_bulk)
    : d.questions.filter((q) => q.status === "pending");

  return (
    <>
      <PageHeader
        back={{ href: "/admin/review/", label: "Review questions" }}
        title={`${d.chapter.subject_name} ${d.chapter.chapter_no}: ${d.chapter.title}`}
        description="Read each question and its answer. Approve it if it is right and suits the textbook; reject it if it is wrong or unclear."
      />
      {error && <Alert tone="error" className="mb-4">{error}</Alert>}

      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-lg bg-slate-100 p-1 text-sm">
          {(["pending", ...(inBulk ? (["bulk"] as const) : []), "all"] as const).map((f) => (
            <button
              key={f} onClick={() => setFilter(f)} aria-pressed={filter === f}
              className={clsx("rounded-md px-3 py-1.5 font-medium", filter === f ? "bg-white shadow-sm" : "text-slate-600")}
            >
              {f === "pending" ? `To review (${pending})` : f === "bulk" ? `Approved, not read (${inBulk})` : `All (${d.questions.length})`}
            </button>
          ))}
        </div>
        {pending > 0 && (
          <Button variant="secondary" onClick={approveRest} loading={busy === "all"}
                  title="Only use this after you have read them all">
            Approve the {pending} I haven&apos;t decided on
          </Button>
        )}
      </div>

      {shown.length === 0 ? (
        <Alert tone="success"><span className="inline-flex items-center gap-2"><CheckCircle2 className="h-4 w-4" aria-hidden /> Nothing left to review in this chapter.</span></Alert>
      ) : (
        <ul className="space-y-3">
          {shown.map((q, i) => (
            <li key={q.id}>
              <Card className={clsx(q.status === "approved" && "border-emerald-300", q.status === "rejected" && "border-rose-300")}>
                <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
                  <span className="font-medium text-slate-500">#{i + 1}</span>
                  <Badge tone="indigo">{q.sub_topic}</Badge>
                  <Badge>{q.difficulty}</Badge>
                  <Badge>{q.type === "true_false" ? "True/False" : "Multiple choice"}</Badge>
                  {q.status === "approved" && !q.approved_in_bulk && <Badge tone="emerald">Approved</Badge>}
                  {q.approved_in_bulk && <Badge tone="amber">Approved in bulk, not read</Badge>}
                  {q.status === "rejected" && <Badge tone="rose">Rejected</Badge>}
                  {q.changed_since_approved && <Badge tone="amber">Changed since you approved it</Badge>}
                </div>
                <p className="font-medium text-slate-900">{q.stem}</p>
                <ul className="mt-3 space-y-1.5 text-sm">
                  {q.options.map((o) => (
                    <li key={o.key} className={clsx("flex gap-2 rounded-md px-2 py-1.5", o.key === q.correct_answer ? "bg-emerald-50 text-emerald-900" : "text-slate-700")}>
                      <span className="font-semibold">{o.key}.</span><span>{o.text}</span>
                      {o.key === q.correct_answer && <span className="ml-auto text-xs font-semibold">Correct answer</span>}
                    </li>
                  ))}
                </ul>
                <p className="mt-3 rounded-md bg-slate-50 p-3 text-sm text-slate-700"><span className="font-medium">Explanation: </span>{q.explanation}</p>
                <div className="mt-4 flex flex-wrap gap-2">
                  {q.status !== "approved" && <Button onClick={() => decide(q, "approve")} loading={busy === q.id}>Approve</Button>}
                  {q.approved_in_bulk && <Button onClick={() => decide(q, "approve")} loading={busy === q.id}>I&apos;ve read this</Button>}
                  {q.status !== "rejected" && <Button variant="secondary" className="!text-rose-700" onClick={() => decide(q, "reject")} disabled={busy === q.id}>Reject</Button>}
                  {q.status !== "pending" && <Button variant="ghost" onClick={() => decide(q, "reset")} disabled={busy === q.id}>Undo</Button>}
                </div>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
