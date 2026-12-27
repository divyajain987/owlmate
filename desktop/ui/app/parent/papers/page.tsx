"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Download, FileText, Trash2 } from "lucide-react";
import clsx from "clsx";
import { api, ApiError } from "@/lib/api";
import type { Child, Paper, PaperBank, PaperRow, QGroup } from "@/lib/types";
import { Alert, Badge, Button, Card, EmptyState, Loading, PageHeader, SectionTitle, SelectField, TextField } from "@/components/ui";

const KINDS: { group: QGroup; label: string; count: number; marks: number }[] = [
  { group: "objective", label: "Objective (multiple choice, true or false)", count: 10, marks: 1 },
  { group: "short", label: "Short answer", count: 5, marks: 2 },
  { group: "long", label: "Long answer", count: 2, marks: 5 },
];
const input = "block w-20 rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30";

export default function PapersPage() {
  const [children, setChildren] = useState<Child[] | null>(null);
  const [childId, setChildId] = useState<number | null>(null);
  const [bank, setBank] = useState<PaperBank | null>(null);
  const [subject, setSubject] = useState("");
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [sections, setSections] = useState(KINDS.map((k) => ({ group: k.group, count: k.count, marks: k.marks })));
  const [mix, setMix] = useState({ easy: 40, medium: 40, hard: 20 });
  const [paper, setPaper] = useState<Paper | null>(null);
  const [recent, setRecent] = useState<PaperRow[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [fields, setFields] = useState<Record<string, string>>({});

  const loadRecent = useCallback(() => api.get<PaperRow[]>("/parent/papers").then(setRecent).catch(() => undefined), []);
  useEffect(() => {
    api.get<Child[]>("/parent/children").then((c) => { setChildren(c); setChildId(c[0]?.id ?? null); }).catch((e) => setError(e.message));
    loadRecent();
  }, [loadRecent]);
  useEffect(() => {
    if (!childId) return;
    setBank(null); setSubject(""); setPicked(new Set());
    api.get<PaperBank>(`/parent/papers/bank?student_id=${childId}`).then(setBank).catch((e) => setError(e.message));
  }, [childId]);

  const current = bank?.subjects.find((s) => s.subject === subject) ?? null;
  const chosen = useMemo(() => (current?.chapters ?? []).filter((c) => picked.has(c.key)), [current, picked]);
  const available = (g: QGroup) => chosen.reduce((n, c) => n + c.counts[g], 0);
  const asked = sections.reduce((n, s) => n + s.count, 0);
  const marks = sections.reduce((n, s) => n + s.count * s.marks, 0);

  async function make(ev: React.FormEvent<HTMLFormElement>) {
    ev.preventDefault();
    const f = new FormData(ev.currentTarget);
    setBusy(true); setError(""); setFields({});
    try {
      const p = await api.post<Paper>("/parent/papers", {
        student_id: childId, subject, chapter_keys: chosen.map((c) => c.key),
        sections: sections.filter((s) => s.count > 0).map((s) => ({ group: s.group, count: s.count, marks_each: s.marks })),
        mix, title: String(f.get("title") || ""), school: String(f.get("school") || bank?.student.school || ""),
        exam_name: String(f.get("exam_name") || ""), duration: String(f.get("duration") || ""),
        instructions: String(f.get("instructions") || "").split("\n"),
      });
      setPaper(p);
      loadRecent();
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (e) {
      if (e instanceof ApiError) { setError(e.message); setFields(e.fields); } else setError("Couldn't make the paper.");
    } finally { setBusy(false); }
  }
  async function open(id: number) {
    try { setPaper(await api.get<Paper>(`/parent/papers/${id}`)); window.scrollTo({ top: 0 }); } catch (e) { setError(e instanceof Error ? e.message : "Couldn't open it."); }
  }
  async function remove(id: number) {
    await api.delete(`/parent/papers/${id}`).catch(() => undefined);
    if (paper?.id === id) setPaper(null);
    loadRecent();
  }

  if (!children) return error ? <Alert tone="error">{error}</Alert> : <Loading />;
  if (children.length === 0) {
    return (<><PageHeader title="Papers" /><EmptyState title="Add a child first">Papers follow a child&apos;s grade and board.</EmptyState></>);
  }

  return (
    <>
      <PageHeader title="Papers" description="Make a practice paper from the question bank, then print it as a PDF, with or without the answer key." />
      {error && <Alert tone="error" className="mb-4">{error}</Alert>}

      {paper && <PaperPreview paper={paper} onClose={() => setPaper(null)} onDelete={() => remove(paper.id)} />}

      <SectionTitle>Make a new paper</SectionTitle>
      <form noValidate onSubmit={make}>
        <Card>
          <div className="grid gap-x-4 sm:grid-cols-2">
            <SelectField name="child" label="For" value={String(childId ?? "")} onChange={(e) => setChildId(Number(e.target.value))}
              options={children.map((c) => [String(c.id), `${c.first_name} (Grade ${c.grade})`])} hint={bank ? `${bank.student.board_name}, Grade ${bank.student.grade}: the paper uses this child's board.` : undefined} />
            <SelectField name="subject" label="Subject" value={subject} error={fields.subject}
              onChange={(e) => { setSubject(e.target.value); setPicked(new Set()); }}
              options={(bank?.subjects ?? []).map((s) => [s.subject, s.name])} />
          </div>

          {current && (
            <>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <p className="text-sm font-semibold text-slate-900">Chapters</p>
                <Button type="button" variant="secondary" className="!px-3 !py-1" onClick={() => setPicked(new Set(picked.size === current.chapters.length ? [] : current.chapters.map((c) => c.key)))}>
                  {picked.size === current.chapters.length ? "Clear all" : "Select all"}
                </Button>
                <span className="text-xs text-slate-500">{picked.size} of {current.chapters.length} chosen</span>
              </div>
              <ul className="mt-2 grid gap-2 sm:grid-cols-2">
                {current.chapters.map((c) => (
                  <li key={c.key}>
                    <label className={clsx("flex cursor-pointer items-start gap-2 rounded-lg border-2 p-2.5 text-sm", picked.has(c.key) ? "border-indigo-500 bg-indigo-50/50" : "border-slate-200")}>
                      <input type="checkbox" className="mt-0.5 h-4 w-4 rounded border-slate-300" checked={picked.has(c.key)}
                        onChange={() => setPicked((p) => { const n = new Set(p); if (n.has(c.key)) n.delete(c.key); else n.add(c.key); return n; })} />
                      <span><span className="font-medium text-slate-900">{c.chapter_no}. {c.title}</span>
                        <span className="block text-xs text-slate-500">{c.counts.objective} objective · {c.counts.short} short · {c.counts.long} long</span></span>
                    </label>
                  </li>
                ))}
              </ul>
              {fields.chapter_keys && <p className="mt-1 text-xs text-rose-600">{fields.chapter_keys}</p>}

              <p className="mb-1 mt-5 text-sm font-semibold text-slate-900">Sections</p>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead><tr className="text-left text-xs text-slate-500"><th className="py-1 font-medium">Kind of question</th><th className="font-medium">How many</th><th className="font-medium">Marks each</th><th className="font-medium">Found</th></tr></thead>
                  <tbody>
                    {sections.map((s, i) => (
                      <tr key={s.group} className="border-t border-slate-100">
                        <td className="py-2 pr-3 text-slate-900">{KINDS[i].label}</td>
                        <td><input type="number" min={0} max={80} className={input} value={s.count} aria-label={`${KINDS[i].label}: how many`}
                          onChange={(e) => setSections((all) => all.map((x, j) => j === i ? { ...x, count: Math.max(0, Number(e.target.value) || 0) } : x))} /></td>
                        <td><input type="number" min={0.5} step={0.5} max={20} className={input} value={s.marks} aria-label={`${KINDS[i].label}: marks each`}
                          onChange={(e) => setSections((all) => all.map((x, j) => j === i ? { ...x, marks: Math.max(0.5, Number(e.target.value) || 1) } : x))} /></td>
                        <td className={clsx("text-xs", chosen.length && available(s.group) < s.count ? "font-semibold text-amber-700" : "text-slate-500")}>{chosen.length ? `${available(s.group)} available` : ""}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="mt-1 text-xs text-slate-600">About {asked} questions, around {marks} marks. Questions worth other marks may be used if there are not enough that match.</p>

              <p className="mb-1 mt-5 text-sm font-semibold text-slate-900">Easy, medium and hard mix <span className="font-normal text-slate-500">(shares, not percentages)</span></p>
              <div className="flex flex-wrap gap-4">
                {(["easy", "medium", "hard"] as const).map((l) => (
                  <label key={l} className="text-sm text-slate-800">{l[0].toUpperCase() + l.slice(1)}{" "}
                    <input type="number" min={0} max={100} className={input} value={mix[l]} onChange={(e) => setMix((m) => ({ ...m, [l]: Math.max(0, Number(e.target.value) || 0) }))} /></label>
                ))}
              </div>
              {fields.mix && <p className="mt-1 text-xs text-rose-600">{fields.mix}</p>}

              <details className="mt-5">
                <summary className="cursor-pointer text-sm font-semibold text-slate-900">Heading and instructions (optional)</summary>
                <div className="mt-3 grid gap-x-4 sm:grid-cols-2">
                  <TextField name="title" label="Title" optional placeholder="Maths half-yearly practice" maxLength={120} />
                  <TextField name="school" label="School name" optional defaultValue={bank?.student.school ?? ""} maxLength={120} />
                  <TextField name="exam_name" label="Exam" optional placeholder="Half-yearly" maxLength={100} />
                  <TextField name="duration" label="Time allowed" optional placeholder="1 hour 30 minutes" maxLength={40} />
                </div>
                <label htmlFor="instructions" className="mt-1 block text-sm font-medium text-slate-800">Instructions <span className="font-normal text-slate-500">(one per line; leave empty for the usual ones)</span></label>
                <textarea id="instructions" name="instructions" rows={3} maxLength={1200} className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
              </details>
              {fields.sections && <Alert tone="error" className="mt-3">{fields.sections}</Alert>}
              <Button type="submit" loading={busy} disabled={picked.size === 0 || asked === 0} className="mt-5">Make the paper</Button>
            </>
          )}
        </Card>
      </form>

      {recent.length > 0 && (
        <>
          <SectionTitle>Papers you made</SectionTitle>
          <ul className="space-y-2">
            {recent.map((r) => (
              <li key={r.id}>
                <Card className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="font-medium text-slate-900">{r.title}</p>
                    <p className="text-xs text-slate-500">For {r.for} · {r.questions} questions · {r.total_marks} marks · {r.created_at.slice(0, 10)}</p>
                  </div>
                  <div className="flex flex-wrap gap-1">
                    <Button variant="secondary" className="!px-3 !py-1.5" onClick={() => open(r.id)}><FileText className="h-4 w-4" aria-hidden /> Open</Button>
                    <a className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-semibold text-slate-800 hover:bg-slate-50" href={`/api/parent/papers/${r.id}/pdf`}><Download className="h-4 w-4" aria-hidden /> PDF</a>
                    <Button variant="ghost" className="!text-rose-700" onClick={() => remove(r.id)} aria-label={`Delete ${r.title}`}><Trash2 className="h-4 w-4" aria-hidden /></Button>
                  </div>
                </Card>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}

function PaperPreview({ paper, onClose, onDelete }: { paper: Paper; onClose: () => void; onDelete: () => void }) {
  return (
    <Card className="mb-6 border-indigo-300">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">{paper.title}</h2>
          <p className="text-sm text-slate-600">For {paper.for} · {paper.subject_name} · {paper.board_name} · {paper.question_count} questions · {paper.total_marks} marks</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <a className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700" href={`/api/parent/papers/${paper.id}/pdf`}><Download className="h-4 w-4" aria-hidden /> Paper PDF</a>
          <a className="inline-flex items-center gap-1 rounded-lg border border-indigo-300 bg-white px-4 py-2 text-sm font-semibold text-indigo-700 hover:bg-indigo-50" href={`/api/parent/papers/${paper.id}/pdf?answers=true`}><Download className="h-4 w-4" aria-hidden /> With answer key</a>
          <Button variant="ghost" onClick={onClose}>Close</Button>
        </div>
      </div>
      {paper.warnings.map((w) => <Alert key={w} tone="warning" className="mt-3">{w}</Alert>)}
      <div className="mt-4 space-y-4">
        {paper.sections.map((s) => (
          <div key={s.name}>
            <p className="text-sm font-semibold text-slate-900">{s.name}: {s.title} <Badge>{s.marks} marks</Badge></p>
            <ol className="mt-1 space-y-1 text-sm text-slate-800">
              {s.questions.map((q) => (
                <li key={q.id} className="flex gap-2"><span className="w-6 shrink-0 text-right text-slate-500">{q.number}.</span>
                  <span className="min-w-0 flex-1">{q.stem}</span><span className="shrink-0 text-xs text-slate-500">{q.difficulty} · [{q.marks}]</span></li>
              ))}
            </ol>
          </div>
        ))}
      </div>
      <div className="mt-4 flex items-center gap-2 border-t border-slate-100 pt-3 text-xs text-slate-500">
        Questions are drawn again each time you make a paper, and avoid ones used in this child&apos;s earlier papers.
        <Button variant="ghost" className="ml-auto !text-rose-700" onClick={onDelete}>Delete this paper</Button>
      </div>
    </Card>
  );
}
