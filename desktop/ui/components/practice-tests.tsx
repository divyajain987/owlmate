"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Download, FileText, FileUp, Trash2 } from "lucide-react";
import clsx from "clsx";
import { api, ApiError } from "@/lib/api";
import type { CalendarEvent, Child, Paper, PaperBank, PaperRow, QGroup, SyllabusMatch } from "@/lib/types";
import { Alert, Badge, Button, Card, EmptyState, Loading, SectionTitle, SelectField, TextField } from "@/components/ui";

const KINDS: { group: QGroup; label: string; count: number; marks: number }[] = [
  { group: "objective", label: "Objective (multiple choice, true or false)", count: 10, marks: 1 },
  { group: "short", label: "Short answer", count: 5, marks: 2 },
  { group: "long", label: "Long answer", count: 2, marks: 5 },
];
const input = "block w-20 rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30";
const pill = (on: boolean) => clsx("rounded-lg border-2 px-3 py-1.5 text-sm font-semibold transition-colors", on ? "border-indigo-600 bg-indigo-600 text-white" : "border-slate-200 bg-white text-slate-800 hover:border-slate-300");

type Cover = "chapters" | "exam" | "upload";
type Layout = "custom" | "template";
interface Template { source: "text" | "ai"; total_marks: number; counted_marks: number; questions: number; notes: string[]; sections: { group: QGroup; count: number; marks_each: number; marks: number }[] }

/** The practice test generator, inside Study plan: pick what it covers (chapters, an exam's syllabus, or an uploaded
 *  syllabus), how it is set out (your own sections, or the pattern of an old paper), then preview and download a PDF. */
export function PracticeTestGenerator({ children }: { children: Child[] }) {
  const [childId, setChildId] = useState<number | null>(children[0]?.id ?? null);
  const [bank, setBank] = useState<PaperBank | null>(null);
  const [subject, setSubject] = useState("");
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [cover, setCover] = useState<Cover>("chapters");
  const [exams, setExams] = useState<CalendarEvent[]>([]);
  const [examId, setExamId] = useState("");
  const [layout, setLayout] = useState<Layout>("custom");
  const [sections, setSections] = useState(KINDS.map((k) => ({ group: k.group, count: k.count, marks: k.marks })));
  const [template, setTemplate] = useState<Template | null>(null);
  const [mix, setMix] = useState({ easy: 40, medium: 40, hard: 20 });
  const [paper, setPaper] = useState<Paper | null>(null);
  const [recent, setRecent] = useState<PaperRow[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [fields, setFields] = useState<Record<string, string>>({});
  const [examTitle, setExamTitle] = useState("");

  const loadRecent = useCallback(() => api.get<PaperRow[]>("/parent/papers").then(setRecent).catch(() => undefined), []);
  useEffect(() => { loadRecent(); }, [loadRecent]);
  useEffect(() => {
    if (!childId) return;
    setBank(null); setSubject(""); setPicked(new Set()); setExamId(""); setExamTitle("");
    api.get<PaperBank>(`/parent/papers/bank?student_id=${childId}`).then(setBank).catch((e) => setError(e.message));
    api.get<CalendarEvent[]>(`/parent/calendar?student_id=${childId}`)
      .then((all) => setExams(all.filter((e) => e.kind === "exam" && e.chapters.length > 0)))
      .catch(() => setExams([]));
  }, [childId]);

  const current = bank?.subjects.find((s) => s.subject === subject) ?? null;
  const chosen = useMemo(() => (current?.chapters ?? []).filter((c) => picked.has(c.key)), [current, picked]);
  const available = (g: QGroup) => chosen.reduce((n, c) => n + c.counts[g], 0);
  const asked = sections.reduce((n, s) => n + s.count, 0);
  const marks = sections.reduce((n, s) => n + s.count * s.marks, 0);
  const examsHere = exams.filter((e) => !e.subject || !subject || e.subject === subject);

  function chooseExam(id: string) {
    setExamId(id);
    const e = exams.find((x) => String(x.id) === id);
    if (!e) { setExamTitle(""); return; }
    setExamTitle(e.title);
    const subj = e.subject ?? e.chapters[0]?.key.split("-").slice(1, -1).join("-") ?? "";
    const target = bank?.subjects.find((s) => s.subject === subj) ?? current;
    if (target) {
      setSubject(target.subject);
      const keys = new Set(e.chapters.map((c) => c.key));
      setPicked(new Set(target.chapters.filter((c) => keys.has(c.key)).map((c) => c.key)));
    }
  }

  async function make(ev: React.FormEvent<HTMLFormElement>) {
    ev.preventDefault();
    const f = new FormData(ev.currentTarget);
    setBusy(true); setError(""); setFields({});
    try {
      const p = await api.post<Paper>("/parent/papers", {
        student_id: childId, subject, chapter_keys: chosen.map((c) => c.key),
        sections: sections.filter((s) => s.count > 0).map((s) => ({ group: s.group, count: s.count, marks_each: s.marks })),
        mix, target_marks: layout === "template" && template ? template.total_marks : null,
        title: String(f.get("title") || ""), school: String(f.get("school") || bank?.student.school || ""),
        exam_name: String(f.get("exam_name") || examTitle || ""), duration: String(f.get("duration") || ""),
        instructions: String(f.get("instructions") || "").split("\n"),
      });
      setPaper(p);
      loadRecent();
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (e) {
      if (e instanceof ApiError) { setError(e.message); setFields(e.fields); } else setError("Couldn't make the practice test.");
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

  function useTemplate(t: Template) {
    setTemplate(t);
    const by = Object.fromEntries(t.sections.map((s) => [s.group, s]));
    setSections(KINDS.map((k) => ({ group: k.group, count: by[k.group]?.count ?? 0, marks: by[k.group]?.marks_each ?? k.marks })));
  }

  if (children.length === 0) return <EmptyState title="Add a child first">Practice tests follow a child&apos;s grade and board.</EmptyState>;

  return (
    <>
      {error && <Alert tone="error" className="mb-4">{error}</Alert>}
      {paper && <TestPreview paper={paper} onClose={() => setPaper(null)} onDelete={() => remove(paper.id)} />}

      <Card>
        <h2 className="text-lg font-semibold text-slate-900">Practice Test Generator</h2>
        <p className="mt-1 text-sm text-slate-600">Make a practice test from the question bank, then print it as a PDF, with or without the answer key.</p>
        <form noValidate onSubmit={make} className="mt-4">
          <div className="grid gap-x-4 sm:grid-cols-2">
            <SelectField name="child" label="For" value={String(childId ?? "")} onChange={(e) => setChildId(Number(e.target.value))}
              options={children.map((c) => [String(c.id), `${c.first_name} (Grade ${c.grade})`])}
              hint={bank ? `${bank.student.board_name}, Grade ${bank.student.grade}: the test uses this child's board.` : undefined} />
            <SelectField name="subject" label="Subject" value={subject} error={fields.subject}
              onChange={(e) => { setSubject(e.target.value); setPicked(new Set()); setExamId(""); }}
              options={(bank?.subjects ?? []).map((s) => [s.subject, s.name])} />
          </div>

          {/* ---- 1. what it covers ---- */}
          <p className="mb-2 mt-4 text-sm font-semibold text-slate-900">1. What should it cover?</p>
          <div role="radiogroup" aria-label="What the test covers" className="flex flex-wrap gap-2">
            <button type="button" role="radio" aria-checked={cover === "chapters"} className={pill(cover === "chapters")} onClick={() => setCover("chapters")}>Choose chapters</button>
            <button type="button" role="radio" aria-checked={cover === "exam"} className={pill(cover === "exam")} onClick={() => setCover("exam")}>An exam&apos;s syllabus</button>
            <button type="button" role="radio" aria-checked={cover === "upload"} className={pill(cover === "upload")} onClick={() => setCover("upload")}>Upload a syllabus</button>
          </div>

          {cover === "exam" && (
            <div className="mt-3">
              {examsHere.length === 0 ? (
                <Alert tone="info">
                  No exam in {children.find((c) => c.id === childId)?.first_name}&apos;s calendar has a syllabus attached{subject ? " for this subject" : ""}. Add one to an exam in the
                  Calendar tab, or use <button type="button" className="font-semibold underline" onClick={() => setCover("upload")}>Upload a syllabus</button> here.
                </Alert>
              ) : (
                <SelectField name="exam" label="Exam from the academic calendar" value={examId} placeholder="Choose an exam" onChange={(e) => chooseExam(e.target.value)}
                  options={examsHere.map((e) => [String(e.id), `${e.title} · ${e.start_date} · ${e.chapters.length} chapter${e.chapters.length === 1 ? "" : "s"}`])}
                  hint="Its chapters are ticked below. You can change them." />
              )}
            </div>
          )}
          {cover === "upload" && childId && (
            <SyllabusUpload childId={childId} subject={subject} bank={bank} onMatched={(sub, keys) => { if (sub) setSubject(sub); setPicked(new Set(keys)); setExamId(""); }} />
          )}

          {current ? (
            <>
              <div className="mt-4 flex flex-wrap items-center gap-2">
                <p className="text-sm font-medium text-slate-900">Chapters</p>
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

              {/* ---- 2. how it is set out ---- */}
              <p className="mb-2 mt-6 text-sm font-semibold text-slate-900">2. How should it be set out?</p>
              <div role="radiogroup" aria-label="How the test is set out" className="flex flex-wrap gap-2">
                <button type="button" role="radio" aria-checked={layout === "custom"} className={pill(layout === "custom")} onClick={() => setLayout("custom")}>Choose the sections myself</button>
                <button type="button" role="radio" aria-checked={layout === "template"} className={pill(layout === "template")} onClick={() => setLayout("template")}>Copy an old paper&apos;s pattern</button>
              </div>
              {layout === "template" && <TemplateUpload template={template} onRead={useTemplate} onClear={() => setTemplate(null)} />}

              {(layout === "custom" || template) && (
                <>
                  <p className="mb-1 mt-4 text-sm font-medium text-slate-900">{layout === "template" ? "Sections found in your old paper (change them if needed)" : "Sections"}</p>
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
                  <p className="mt-1 text-xs text-slate-600">
                    About {asked} questions, around {marks} marks{layout === "template" && template ? ` (your old paper: ${template.total_marks} marks)` : ""}.
                    Questions worth other marks may be used if there are not enough that match.
                  </p>
                </>
              )}

              <p className="mb-1 mt-5 text-sm font-medium text-slate-900">Easy, medium and hard mix <span className="font-normal text-slate-500">(shares, not percentages)</span></p>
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
                  <TextField name="title" label="Title" optional placeholder="Maths practice test" maxLength={120} />
                  <TextField name="school" label="School name" optional defaultValue={bank?.student.school ?? ""} maxLength={120} />
                  <TextField key={examTitle} name="exam_name" label="Exam" optional defaultValue={examTitle} placeholder="Half-yearly" maxLength={100} />
                  <TextField name="duration" label="Time allowed" optional placeholder="1 hour 30 minutes" maxLength={40} />
                </div>
                <label htmlFor="instructions" className="mt-1 block text-sm font-medium text-slate-800">Instructions <span className="font-normal text-slate-500">(one per line; leave empty for the usual ones)</span></label>
                <textarea id="instructions" name="instructions" rows={3} maxLength={1200} className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
              </details>
              {fields.sections && <Alert tone="error" className="mt-3">{fields.sections}</Alert>}
              <Button type="submit" loading={busy} disabled={picked.size === 0 || asked === 0 || (layout === "template" && !template)} className="mt-5">Make a practice test</Button>
            </>
          ) : (
            <p className="mt-4 text-sm text-slate-500">Choose a subject to see its chapters.</p>
          )}
        </form>
      </Card>

      {recent.length > 0 && (
        <>
          <SectionTitle>Practice tests you made</SectionTitle>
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

/** Upload or paste a syllabus; the chapters it names are suggested and ticked, and the parent can change them. */
function SyllabusUpload({ childId, subject, bank, onMatched }: { childId: number; subject: string; bank: PaperBank | null; onMatched: (subject: string | null, keys: string[]) => void }) {
  const [text, setText] = useState("");
  const [fileName, setFileName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<SyllabusMatch | null>(null);
  const file = useRef<HTMLInputElement>(null);

  async function readFile(f: File | undefined) {
    setError("");
    if (!f) return;
    setBusy(true);
    try {
      const form = new FormData();
      form.append("file", f);
      const r = await api.upload<{ text: string }>("/parent/calendar/syllabus/read", form);
      setText(r.text); setFileName(f.name); setResult(null);
    } catch (e) { setError(e instanceof Error ? e.message : "Couldn't read that file."); } finally { setBusy(false); }
  }
  async function match() {
    setBusy(true); setError("");
    try {
      const r = await api.post<SyllabusMatch>("/parent/calendar/syllabus/match", { text, student_id: childId, subject: subject || null });
      setResult(r);
      // with no subject chosen yet, use the subject that most of the matched chapters belong to
      const mine = new Set((bank?.subjects ?? []).map((s) => s.subject));
      const counts: Record<string, number> = {};
      r.matched.forEach((m) => { if (mine.has(m.subject)) counts[m.subject] = (counts[m.subject] ?? 0) + 1; });
      const top = subject || Object.entries(counts).sort((a, b) => b[1] - a[1])[0]?.[0] || null;
      onMatched(top, r.matched.filter((m) => m.subject === top).map((m) => m.key));
    } catch (e) { setError(e instanceof Error ? e.message : "Couldn't match that."); } finally { setBusy(false); }
  }

  return (
    <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-3">
      <p className="text-sm text-slate-600">Paste the syllabus, or upload a text file or a PDF with real text. The chapters it names are ticked below; you can change them. Nothing is saved.</p>
      <textarea aria-label="Syllabus" rows={4} maxLength={20000} value={text} onChange={(e) => { setText(e.target.value); setResult(null); }}
        className="mt-2 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" placeholder="For example: Fractions, Symmetry, chapters 7 to 9" />
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <input ref={file} type="file" accept=".txt,.md,.csv,.pdf,text/plain,application/pdf" className="hidden" onChange={(e) => readFile(e.target.files?.[0])} />
        <Button type="button" variant="secondary" onClick={() => file.current?.click()}><FileUp className="h-4 w-4" aria-hidden /> Upload a file</Button>
        {fileName && <span className="text-xs text-slate-600">{fileName}</span>}
        <Button type="button" onClick={match} loading={busy} disabled={!text.trim()}>Find the chapters</Button>
      </div>
      {error && <Alert tone="error" className="mt-2">{error}</Alert>}
      {result && (
        <div className="mt-3 text-sm text-slate-700">
          {result.matched.length === 0
            ? <Alert tone="warning">Nothing in that syllabus matched a chapter{subject ? " of this subject" : ""}. Tick chapters yourself below.</Alert>
            : <p>Found {result.matched.length} chapter{result.matched.length === 1 ? "" : "s"}: {result.matched.map((m) => `${m.chapter_no}. ${m.title}`).join(", ")}.</p>}
          {result.ambiguous.length > 0 && <p className="mt-1 text-xs text-slate-600">Too general to choose: {result.ambiguous.map((a) => `“${a.text}”`).join(", ")}.</p>}
          {result.not_found.length > 0 && <p className="mt-1 text-xs text-slate-600">Not found: {result.not_found.map((n) => `“${n}”`).join(", ")}.</p>}
        </div>
      )}
    </div>
  );
}

/** Upload an old paper; the total marks and how many questions of each kind are read from it. */
function TemplateUpload({ template, onRead, onClear }: { template: Template | null; onRead: (t: Template) => void; onClear: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [needsAi, setNeedsAi] = useState(false);
  const [sendAi, setSendAi] = useState(false);
  const [name, setName] = useState("");
  const file = useRef<HTMLInputElement>(null);
  const picked = useRef<File | null>(null);

  async function read(f: File, ai: boolean) {
    setBusy(true); setError("");
    try {
      const form = new FormData();
      form.append("file", f);
      if (ai) form.append("use_ai", "true");
      onRead(await api.upload<Template>("/parent/papers/template", form));
      setNeedsAi(false);
    } catch (e) {
      if (e instanceof ApiError && e.code === "needs_ai") setNeedsAi(true);
      setError(e instanceof Error ? e.message : "Couldn't read that paper.");
    } finally { setBusy(false); }
  }

  return (
    <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-3">
      <p className="text-sm text-slate-600">
        Upload any old paper (a PDF, a photo or a text file). The total marks and how many objective, short and long questions it had are read from it,
        and the new test follows the same pattern. Its questions are not copied, and the file is not kept.
      </p>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <input ref={file} type="file" accept=".pdf,.png,.jpg,.jpeg,.txt,application/pdf,image/png,image/jpeg,text/plain" className="hidden"
          onChange={(e) => { const f = e.target.files?.[0]; if (f) { picked.current = f; setName(f.name); setNeedsAi(false); onClear(); read(f, false); } }} />
        <Button type="button" variant="secondary" onClick={() => file.current?.click()} loading={busy}><FileUp className="h-4 w-4" aria-hidden /> Upload an old paper</Button>
        {name && <span className="text-xs text-slate-600">{name}</span>}
      </div>
      {error && <Alert tone={needsAi ? "warning" : "error"} className="mt-2">{error}</Alert>}
      {needsAi && picked.current && (
        <div className="mt-2">
          <label className="flex items-start gap-2 text-sm text-slate-800">
            <input type="checkbox" className="mt-0.5 h-4 w-4 rounded border-slate-300" checked={sendAi} onChange={(e) => setSendAi(e.target.checked)} />
            <span>I understand the pages of this paper will be <strong>sent to Anthropic&apos;s Claude</strong> over the internet to be read. They are not kept.</span>
          </label>
          <Button type="button" className="mt-2" disabled={!sendAi} loading={busy} onClick={() => picked.current && read(picked.current, true)}>Let Claude read it</Button>
        </div>
      )}
      {template && (
        <div className="mt-3 text-sm text-slate-800" aria-live="polite">
          <p className="font-medium text-slate-900">
            Found: {template.total_marks} marks, {template.questions} questions
            {" "}<Badge tone={template.source === "ai" ? "indigo" : "emerald"}>{template.source === "ai" ? "read by Claude" : "read here"}</Badge>
          </p>
          <ul className="mt-1 list-disc pl-5 text-slate-700">
            {template.sections.map((s) => <li key={s.group}>{s.count} {s.group === "objective" ? "objective" : s.group === "short" ? "short answer" : "long answer"} × {s.marks_each} mark{s.marks_each === 1 ? "" : "s"} = {s.marks}</li>)}
          </ul>
          {template.notes.map((n) => <p key={n} className="mt-1 text-xs text-amber-800">{n}</p>)}
        </div>
      )}
    </div>
  );
}

function TestPreview({ paper, onClose, onDelete }: { paper: Paper; onClose: () => void; onDelete: () => void }) {
  return (
    <Card className="mb-6 border-indigo-300">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">{paper.title}</h2>
          <p className="text-sm text-slate-600">For {paper.for} · {paper.subject_name} · {paper.board_name} · {paper.question_count} questions · {paper.total_marks} marks</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <a className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700" href={`/api/parent/papers/${paper.id}/pdf`}><Download className="h-4 w-4" aria-hidden /> Test PDF</a>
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
        Questions are drawn again each time you make a practice test, and avoid ones used in this child&apos;s earlier tests.
        <Button variant="ghost" className="ml-auto !text-rose-700" onClick={onDelete}>Delete this test</Button>
      </div>
    </Card>
  );
}
