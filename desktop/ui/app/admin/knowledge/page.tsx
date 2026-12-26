"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import clsx from "clsx";
import { api, ApiError } from "@/lib/api";
import type { KbCandidate, KbGroup } from "@/lib/types";
import { Alert, Badge, Button, Card, EmptyState, Loading, PageHeader } from "@/components/ui";

type Tab = "pending" | "approved" | "rejected";
const TABS: { id: Tab; label: string }[] = [
  { id: "pending", label: "To review" }, { id: "approved", label: "In the question bank" }, { id: "rejected", label: "Rejected" },
];
const TYPE_NAMES: Record<string, string> = {
  mcq: "Multiple choice", true_false: "True or false", short: "Short answer", long: "Long answer", fill_blank: "Fill in the blank",
  match: "Match", diagram: "Diagram", source_based: "Source based",
};
const control = "block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30";

export default function KnowledgePage() {
  return <Suspense fallback={<Loading />}><Review /></Suspense>;
}

function Review() {
  const source = useSearchParams().get("source");
  const [tab, setTab] = useState<Tab>("pending");
  const [groups, setGroups] = useState<KbGroup[] | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(() => {
    api.get<KbGroup[]>(`/admin/kb/candidates?status=${tab}${source ? `&source_id=${source}` : ""}`).then(setGroups).catch((e) => setError(e.message));
  }, [tab, source]);
  useEffect(() => { setGroups(null); load(); }, [load]);

  return (
    <>
      <PageHeader
        title="Knowledge base"
        description="Questions the AI found in the papers and material you added. Check each one, fix what is wrong, then approve it into the question bank or reject it. Nothing here is seen by a child until you approve it."
      />
      <div role="tablist" aria-label="Questions" className="mb-4 inline-flex flex-wrap rounded-lg bg-slate-100 p-1">
        {TABS.map((t) => (
          <button key={t.id} role="tab" aria-selected={tab === t.id} onClick={() => { setTab(t.id); setNotice(""); }}
            className={clsx("rounded-md px-4 py-1.5 text-sm font-medium", tab === t.id ? "bg-white text-slate-900 shadow-sm" : "text-slate-600 hover:text-slate-900")}>
            {t.label}
          </button>
        ))}
      </div>
      {source && <p className="mb-3 text-sm text-slate-600">Showing one file only. <a className="font-semibold text-indigo-700 hover:underline" href="/admin/knowledge/">Show everything</a></p>}
      {notice && <Alert tone="success" className="mb-4">{notice}</Alert>}
      {error && <Alert tone="error" className="mb-4">{error}</Alert>}
      {!groups ? <Loading /> : groups.length === 0 ? (
        <EmptyState title={tab === "pending" ? "Nothing to review" : "Nothing here yet"}>
          {tab === "pending" ? "On the Content library page, press “Add to knowledge base” on a paper or worksheet. The questions it finds will wait here for you." : ""}
        </EmptyState>
      ) : (
        <div className="space-y-8">
          {groups.map((g) => <Group key={g.job.id} g={g} tab={tab} reload={load} setNotice={setNotice} setError={setError} />)}
        </div>
      )}
    </>
  );
}

function Group({ g, tab, reload, setNotice, setError }: {
  g: KbGroup; tab: Tab; reload: () => void; setNotice: (s: string) => void; setError: (s: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const ready = g.candidates.filter((c) => !c.problem && !c.needs_figure).length;
  const p = g.job.profile;

  async function approveReady() {
    setBusy(true);
    setError("");
    try {
      const r = await api.post<{ approved: number; left: number }>(`/admin/kb/jobs/${g.job.id}/approve-ready`);
      setNotice(`${r.approved} question${r.approved === 1 ? "" : "s"} added to the question bank.${r.left ? ` ${r.left} left for you to look at.` : ""}`);
      reload();
    } catch (e) { setError(e instanceof Error ? e.message : "Couldn't do that."); }
    finally { setBusy(false); }
  }

  return (
    <section>
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">{g.source_title}</h2>
          <p className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-slate-600">
            <Badge tone="indigo">{g.subject_name}, Grade {g.grade}</Badge>
            <span>{g.job.mode === "extract" ? "Copied from the paper" : "Written from the material"}</span>
            {g.job.pages_sent !== null && <span>{g.job.pages_sent} page{g.job.pages_sent === 1 ? "" : "s"} read</span>}
            <span className="text-slate-400">{g.job.model} · {g.job.prompt_version}</span>
          </p>
        </div>
        {tab === "pending" && ready > 0 && (
          <Button variant="secondary" loading={busy} onClick={approveReady}
            title="Adds every question that is complete and doesn't depend on a picture">Approve the {ready} that are ready</Button>
        )}
      </div>
      {p && (p.marking_notes || p.sections.length > 0) && (
        <Card className="mb-3 !p-4 text-sm">
          <p className="font-semibold text-slate-900">How this paper is set and marked</p>
          <p className="mt-1 text-xs text-slate-600">
            {[p.title, p.total_marks ? `${p.total_marks} marks` : null, p.duration_minutes ? `${p.duration_minutes} minutes` : null, p.has_answer_key ? "answers included" : "no answers in the paper"].filter(Boolean).join(" · ")}
          </p>
          {p.sections.length > 0 && (
            <ul className="mt-2 list-disc space-y-0.5 pl-5 text-slate-700">
              {p.sections.map((s, i) => (
                <li key={i}>{s.name}: {s.question_type}{s.count ? `, ${s.count} questions` : ""}{s.marks_each ? `, ${s.marks_each} mark${s.marks_each === 1 ? "" : "s"} each` : ""}{s.instructions ? `. ${s.instructions}` : ""}</li>
              ))}
            </ul>
          )}
          {p.marking_notes && <p className="mt-2 text-slate-700">{p.marking_notes}</p>}
          {p.difficulty_overview && <p className="mt-1 text-slate-600">{p.difficulty_overview}</p>}
        </Card>
      )}
      <ul className="space-y-3">
        {g.candidates.map((c) => (
          <li key={c.id}><CandidateCard c={c} chapters={g.chapters} tab={tab} reload={reload} setNotice={setNotice} setError={setError} /></li>
        ))}
      </ul>
    </section>
  );
}

function CandidateCard({ c, chapters, tab, reload, setNotice, setError }: {
  c: KbCandidate; chapters: { no: number; title: string }[]; tab: Tab; reload: () => void; setNotice: (s: string) => void; setError: (s: string) => void;
}) {
  const [draft, setDraft] = useState(c);
  const [busy, setBusy] = useState("");
  const [local, setLocal] = useState("");
  const [fields, setFields] = useState<Record<string, string>>({});
  useEffect(() => setDraft(c), [c]);
  const locked = c.status !== "pending";
  const dirty = JSON.stringify([draft.stem, draft.options, draft.answer, draft.explanation, draft.marks, draft.difficulty, draft.chapter_no, draft.sub_topic])
    !== JSON.stringify([c.stem, c.options, c.answer, c.explanation, c.marks, c.difficulty, c.chapter_no, c.sub_topic]);

  async function run(what: string, fn: () => Promise<unknown>, done: string) {
    setBusy(what);
    setLocal("");
    setFields({});
    setError("");
    try { await fn(); setNotice(done); reload(); }
    catch (e) { if (e instanceof ApiError) { setLocal(e.message); setFields(e.fields); } else setLocal("Couldn't do that."); }
    finally { setBusy(""); }
  }
  const save = () => run("save", () => api.patch(`/admin/kb/candidates/${c.id}`, {
    stem: draft.stem, options: draft.options, answer: draft.answer ?? "", explanation: draft.explanation, marks: draft.marks ?? 0,
    difficulty: draft.difficulty, chapter_no: draft.chapter_no, sub_topic: draft.sub_topic,
  }), "Saved.");
  const act = (what: "approve" | "reject" | "reopen", done: string) => run(what, () => api.post(`/admin/kb/candidates/${c.id}/${what}`), done);
  const set = <K extends keyof KbCandidate>(k: K, v: KbCandidate[K]) => setDraft({ ...draft, [k]: v });

  return (
    <Card className="!p-4">
      <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
        {c.number && <Badge>Q{c.number}{c.page ? `, page ${c.page}` : ""}</Badge>}
        <Badge tone="indigo">{TYPE_NAMES[c.qtype] ?? c.qtype}</Badge>
        {c.needs_figure && <Badge tone="amber">Needs a picture or table</Badge>}
        {c.answer && !c.answer_from_paper && <Badge tone="amber">Answer worked out by the AI: check it</Badge>}
        {c.confidence < 0.7 && <Badge tone="rose">Unsure it was read right</Badge>}
        {c.edited && <Badge>Edited</Badge>}
        {c.status === "approved" && <Badge tone="emerald">In the question bank</Badge>}
        {c.status === "pending" && c.problem && <span className="text-rose-700">{c.problem}</span>}
      </div>
      <label className="mb-1 block text-xs font-medium text-slate-700" htmlFor={`stem-${c.id}`}>Question</label>
      <textarea id={`stem-${c.id}`} rows={3} disabled={locked} value={draft.stem} onChange={(e) => set("stem", e.target.value)} className={clsx(control, fields.stem && "border-rose-400")} />
      {fields.stem && <p role="alert" className="mt-1 text-xs font-medium text-rose-600">{fields.stem}</p>}

      {c.qtype === "mcq" && (
        <ul className="mt-2 space-y-1.5">
          {draft.options.map((o, i) => (
            <li key={o.key} className="flex items-center gap-2">
              <input type="radio" name={`ans-${c.id}`} aria-label={`Option ${o.key} is correct`} disabled={locked} checked={(draft.answer ?? "").toUpperCase() === o.key} onChange={() => set("answer", o.key)} />
              <span className="w-5 text-sm font-semibold text-slate-600">{o.key}</span>
              <input aria-label={`Option ${o.key}`} disabled={locked} className={control} value={o.text}
                onChange={(e) => set("options", draft.options.map((x, j) => (j === i ? { ...x, text: e.target.value } : x)))} />
            </li>
          ))}
        </ul>
      )}
      {c.qtype === "true_false" && (
        <div className="mt-2 flex items-center gap-4 text-sm">
          <span className="font-medium text-slate-700">Answer:</span>
          {["True", "False"].map((v) => (
            <label key={v} className="flex items-center gap-1.5">
              <input type="radio" name={`ans-${c.id}`} disabled={locked} checked={(draft.answer ?? "").toLowerCase() === v.toLowerCase()} onChange={() => set("answer", v)} /> {v}
            </label>
          ))}
        </div>
      )}
      {c.qtype !== "mcq" && c.qtype !== "true_false" && (
        <>
          <label className="mb-1 mt-2 block text-xs font-medium text-slate-700" htmlFor={`ans-${c.id}`}>Model answer</label>
          <textarea id={`ans-${c.id}`} rows={2} disabled={locked} value={draft.answer ?? ""} onChange={(e) => set("answer", e.target.value)} className={control} />
          {c.rubric.length > 0 && (
            <ul className="mt-1 list-disc pl-5 text-xs text-slate-600">{c.rubric.map((r, i) => <li key={i}>{r.point} ({r.marks})</li>)}</ul>
          )}
        </>
      )}
      <label className="mb-1 mt-2 block text-xs font-medium text-slate-700" htmlFor={`why-${c.id}`}>Explanation shown to the student</label>
      <textarea id={`why-${c.id}`} rows={2} disabled={locked} value={draft.explanation} onChange={(e) => set("explanation", e.target.value)} className={control} />

      <div className="mt-3 grid gap-3 sm:grid-cols-4">
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700" htmlFor={`ch-${c.id}`}>Chapter</label>
          <select id={`ch-${c.id}`} disabled={locked} className={clsx(control, fields.chapter_no && "border-rose-400")} value={draft.chapter_no ?? ""} onChange={(e) => set("chapter_no", e.target.value ? Number(e.target.value) : null)}>
            <option value="">Choose…</option>
            {chapters.map((ch) => <option key={ch.no} value={ch.no}>{ch.no}. {ch.title}</option>)}
          </select>
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700" htmlFor={`df-${c.id}`}>Difficulty</label>
          <select id={`df-${c.id}`} disabled={locked} className={control} value={draft.difficulty} onChange={(e) => set("difficulty", e.target.value as KbCandidate["difficulty"])}>
            <option value="easy">Easy</option><option value="medium">Medium</option><option value="hard">Hard</option>
          </select>
          {c.difficulty_reason && <p className="mt-1 text-xs text-slate-500">{c.difficulty_reason}</p>}
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700" htmlFor={`mk-${c.id}`}>Marks</label>
          <input id={`mk-${c.id}`} type="number" min={0} step={0.5} disabled={locked} className={control} value={draft.marks ?? ""} onChange={(e) => set("marks", e.target.value === "" ? null : Number(e.target.value))} />
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700" htmlFor={`st-${c.id}`}>Topic</label>
          <input id={`st-${c.id}`} disabled={locked} className={control} value={draft.sub_topic} onChange={(e) => set("sub_topic", e.target.value)} />
        </div>
      </div>
      {local && <Alert tone="error" className="mt-3">{local}</Alert>}
      <div className="mt-3 flex flex-wrap gap-2">
        {tab === "pending" && (
          <>
            {dirty && <Button variant="secondary" loading={busy === "save"} onClick={save}>Save changes</Button>}
            <Button loading={busy === "approve"} disabled={dirty || Boolean(busy)} title={dirty ? "Save your changes first" : undefined}
              onClick={() => act("approve", "Added to the question bank.")}>Approve</Button>
            <Button variant="ghost" className="!text-rose-700" loading={busy === "reject"} onClick={() => act("reject", "Rejected.")}>Reject</Button>
          </>
        )}
        {tab === "approved" && <Button variant="secondary" loading={busy === "reopen"} onClick={() => act("reopen", "Taken out of the question bank.")}>Take back out</Button>}
        {tab === "rejected" && <Button variant="secondary" loading={busy === "reopen"} onClick={() => act("reopen", "Put back to review.")}>Put back</Button>}
      </div>
    </Card>
  );
}
