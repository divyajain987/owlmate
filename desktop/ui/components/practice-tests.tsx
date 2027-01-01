"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowDown, ArrowUp, CalendarClock, Download, FileText, FileUp, Trash2, X } from "lucide-react";
import clsx from "clsx";
import { api, ApiError } from "@/lib/api";
import type { Assignment, CalendarEvent, Child, Paper, PaperBank, PaperLayout, PaperRow, QGroup, SectionKind, SyllabusMatch } from "@/lib/types";
import { Alert, Badge, Button, Card, EmptyState, ResetSelections, SectionTitle, SelectField, TextField } from "@/components/ui";
import { TestMarking } from "@/components/test-marking";

const BANK_KINDS: { group: QGroup; label: string; count: number; marks: number }[] = [
  { group: "objective", label: "Objective questions (multiple choice, true or false)", count: 10, marks: 1 },
  { group: "short", label: "Short answer questions", count: 5, marks: 2 },
  { group: "long", label: "Long answer questions", count: 2, marks: 5 },
];
/** One section of the test being built. */
interface Sec { key: number; kind: SectionKind; group?: QGroup; title: string; count: number; marks: number; topic: string; text: string; themes?: string[]; chapters?: number[] }
let nextKey = 1;
const newSec = (s: Omit<Sec, "key">): Sec => ({ ...s, key: nextKey++ });
const defaultSections = (): Sec[] => BANK_KINDS.map((k) => newSec({ kind: "bank", group: k.group, title: "", count: k.count, marks: k.marks, topic: "", text: "" }));
const LIBRARY_DEFAULTS: Record<Exclude<SectionKind, "bank">, { count: number; marks: number }> = {
  passage: { count: 1, marks: 1 }, writing: { count: 1, marks: 5 }, map: { count: 2, marks: 5 }, diagram: { count: 2, marks: 4 }, own: { count: 0, marks: 2 },
};
const KIND_NAME: Record<string, string> = {
  objective: "Objective questions", short: "Short answer questions", long: "Long answer questions",
  passage: "Reading: unseen passage", writing: "Writing", map: "Map work", diagram: "Diagrams", own: "Your own questions",
};
const ownLines = (t: string) => t.split("\n").map((x) => x.trim()).filter(Boolean);
/** Tomorrow at 6 pm, as the browser's date and time box wants it (2026-12-30T18:00). */
function defaultDue(): string {
  const d = new Date(Date.now() + 24 * 3600 * 1000);
  d.setHours(18, 0, 0, 0);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}
const input = "block w-20 rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30";
const pill = (on: boolean) => clsx("rounded-lg border-2 px-3 py-1.5 text-sm font-semibold transition-colors", on ? "border-indigo-600 bg-indigo-600 text-white" : "border-slate-200 bg-white text-slate-800 hover:border-slate-300");

type Cover = "chapters" | "exam" | "upload";
type Layout = "custom" | "template" | "exam";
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
  const [sections, setSections] = useState<Sec[]>(defaultSections);
  const [template, setTemplate] = useState<Template | null>(null);
  const [customise, setCustomise] = useState(false);
  const [layouts, setLayouts] = useState<PaperLayout[]>([]);
  const [chosenLayout, setChosenLayout] = useState<PaperLayout | null>(null);
  const [mix, setMix] = useState({ easy: 40, medium: 40, hard: 20 });
  const [paper, setPaper] = useState<Paper | null>(null);
  const [recent, setRecent] = useState<PaperRow[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [fields, setFields] = useState<Record<string, string>>({});
  const [examTitle, setExamTitle] = useState("");
  const [resetKey, setResetKey] = useState(0); // remounts the form and the upload boxes, which keep their own text and files

  function resetSelections() {
    const first = children[0]?.id ?? null;
    setPicked(new Set()); setSubject(""); setCover("chapters"); setExamId(""); setExamTitle("");
    setLayout("custom"); setSections(defaultSections());
    setTemplate(null); setChosenLayout(null); setMix({ easy: 40, medium: 40, hard: 20 }); setFields({}); setError("");
    setChildId(first);
    setResetKey((k) => k + 1);
  }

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
  // the exam-style layouts (cyclic test, term exam) of the chosen subject
  useEffect(() => {
    setChosenLayout(null);
    if (!subject) { setLayouts([]); return; }
    api.get<PaperLayout[]>(`/parent/papers/layouts?subject=${subject}`).then(setLayouts).catch(() => setLayouts([]));
  }, [subject]);
  const chosen = useMemo(() => (current?.chapters ?? []).filter((c) => picked.has(c.key)), [current, picked]);
  const available = (g: QGroup) => chosen.reduce((n, c) => n + c.counts[g], 0);
  const asked = sections.reduce((n, s) => n + (s.kind === "own" ? ownLines(s.text).length : s.count), 0);
  const marks = sections.reduce((n, s) => n + (s.kind === "own" ? ownLines(s.text).length * s.marks : s.kind === "passage" ? s.count * 5 : s.count * s.marks), 0);
  const addable = [
    ...BANK_KINDS.map((k) => ({ value: `bank:${k.group}`, label: KIND_NAME[k.group] })),
    ...(current?.section_kinds ?? []).map((k) => ({ value: k.kind, label: KIND_NAME[k.kind] ?? k.title })),
  ];
  // a different subject cannot keep a section only another subject has (a map in a Maths test)
  useEffect(() => {
    const ok = new Set<string>(["bank", ...(current?.section_kinds.map((k) => k.kind) ?? ["own"])]);
    setSections((all) => (all.some((s) => !ok.has(s.kind)) ? all.filter((s) => ok.has(s.kind)) : all));
  }, [current]);
  const patch = (key: number, p: Partial<Sec>) => setSections((all) => all.map((s) => (s.key === key ? { ...s, ...p } : s)));
  const move = (key: number, by: number) => setSections((all) => {
    const i = all.findIndex((s) => s.key === key), j = i + by;
    if (i < 0 || j < 0 || j >= all.length) return all;
    const n = [...all];
    [n[i], n[j]] = [n[j], n[i]];
    return n;
  });
  function addSection(value: string) {
    if (!value) return;
    if (value.startsWith("bank:")) {
      const k = BANK_KINDS.find((x) => x.group === value.slice(5))!;
      setSections((all) => [...all, newSec({ kind: "bank", group: k.group, title: "", count: k.count, marks: k.marks, topic: "", text: "" })]);
    } else {
      const d = LIBRARY_DEFAULTS[value as Exclude<SectionKind, "bank">];
      setSections((all) => [...all, newSec({ kind: value as SectionKind, title: "", count: d.count, marks: d.marks, topic: "", text: "" })]);
    }
  }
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
        sections: sections.filter((s) => (s.kind === "own" ? ownLines(s.text).length > 0 : s.count > 0)).map((s) => ({
          kind: s.kind, group: s.kind === "bank" ? s.group : undefined, title: s.title.trim(), count: s.kind === "own" ? 0 : s.count,
          marks_each: s.kind === "passage" ? 1 : s.marks, topic: s.kind === "writing" ? s.topic : "", text: s.kind === "own" ? ownLines(s.text) : [],
          themes: s.themes ?? [], chapters: s.chapters ?? [],
        })),
        mix, target_marks: layout === "template" && template ? template.total_marks : layout === "exam" && chosenLayout ? chosenLayout.total_marks : null,
        layout_id: layout === "exam" && chosenLayout ? chosenLayout.id : "",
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

  function useLayout(l: PaperLayout) {
    setChosenLayout(l);
    setSections(l.sections.map((s) => newSec({ kind: s.kind, group: s.group ?? undefined, title: s.title, count: s.count, marks: s.marks_each, topic: s.topic, text: "", themes: s.themes, chapters: s.chapters })));
    setMix(l.mix);
    setExamTitle(l.exam_name);
  }

  /** One press: a cyclic test or a term exam like the school's (a paper kept in the library as a layout, else the usual layout). */
  async function makeLike(kind: "cyclic" | "term") {
    const l = layouts.find((x) => x.kind === kind && x.id.startsWith("src-")) ?? layouts.find((x) => x.kind === kind);
    if (!l || !current || !childId) return;
    const chapters = chosen.length ? chosen : current.chapters;
    setBusy(true); setError(""); setFields({});
    try {
      const p = await api.post<Paper>("/parent/papers", {
        student_id: childId, subject, chapter_keys: chapters.map((c) => c.key),
        sections: l.sections.filter((s) => s.count > 0).map((s) => ({
          kind: s.kind, group: s.kind === "bank" ? s.group : undefined, title: s.title, count: s.count,
          marks_each: s.kind === "passage" ? 1 : s.marks_each, topic: s.topic, text: [], themes: s.themes, chapters: s.chapters,
        })),
        mix: l.mix, target_marks: l.total_marks, layout_id: l.id, title: "", school: bank?.student.school || "",
        exam_name: examTitle || l.exam_name, duration: l.duration, instructions: [],
      });
      setPaper(p); loadRecent();
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (e) {
      if (e instanceof ApiError) setError(e.message); else setError("Couldn't make the test.");
    } finally { setBusy(false); }
  }

  function useTemplate(t: Template) {
    setTemplate(t);
    setSections(t.sections.map((s) => newSec({ kind: "bank", group: s.group, title: "", count: s.count, marks: s.marks_each, topic: "", text: "" })));
  }

  if (children.length === 0) return <EmptyState title="Add a child first">Practice tests follow a child&apos;s grade and board.</EmptyState>;

  return (
    <>
      {error && <Alert tone="error" className="mb-4">{error}</Alert>}
      {paper && <TestPreview paper={paper} children={children} onClose={() => setPaper(null)} onDelete={() => remove(paper.id)} />}

      <Card>
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">Practice Test Generator</h2>
            <p className="mt-1 text-sm text-slate-600">Make a practice test from the question bank, then print it as a PDF, with or without the answer key.</p>
          </div>
          <ResetSelections onReset={resetSelections} />
        </div>
        <form key={resetKey} noValidate onSubmit={make} className="mt-4">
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

              {subject && layouts.length > 0 && (
                <div className="mt-6 rounded-lg border border-indigo-200 bg-indigo-50 p-3">
                  <p className="text-sm font-semibold text-slate-900">Quick: make it like my school&apos;s tests</p>
                  <p className="mt-0.5 text-xs text-slate-600">
                    One press makes a whole paper, set out like a school exam{layouts.some((l) => l.id.startsWith("src-")) ? " (using the papers you kept as layouts)" : ""}. It uses the chapters ticked above, or all of them if none are ticked.
                  </p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    <Button type="button" loading={busy} onClick={() => makeLike("cyclic")}>Make a cyclic test (25 marks)</Button>
                    <Button type="button" variant="secondary" loading={busy} onClick={() => makeLike("term")}>Make a term exam (80 marks)</Button>
                  </div>
                </div>
              )}

              {/* ---- 2. customise (closed by default: the quick buttons and the default sections are enough for most) ---- */}
              <div className="mt-6 flex flex-wrap items-center gap-3">
                <Button type="button" variant="secondary" onClick={() => setCustomise((c) => !c)} aria-expanded={customise}>{customise ? "Hide the options" : "Customise the test"}</Button>
                <span className="text-sm text-slate-600">
                  {layout === "exam" && chosenLayout ? `${chosenLayout.name}, ${chosenLayout.total_marks} marks` : layout === "template" && template ? `Like your old paper, ${template.total_marks} marks` : "Usual sections"}
                  {`: about ${asked} questions, around ${marks} marks`}
                </span>
              </div>
              {customise && (
                <div className="mt-2">
              <p className="mb-2 mt-6 text-sm font-semibold text-slate-900">2. How should it be set out?</p>
              <div role="radiogroup" aria-label="How the test is set out" className="flex flex-wrap gap-2">
                <button type="button" role="radio" aria-checked={layout === "custom"} className={pill(layout === "custom")} onClick={() => setLayout("custom")}>Choose the sections myself</button>
                <button type="button" role="radio" aria-checked={layout === "template"} className={pill(layout === "template")} onClick={() => setLayout("template")}>Copy an old paper&apos;s pattern</button>
                <button type="button" role="radio" aria-checked={layout === "exam"} className={pill(layout === "exam")} onClick={() => setLayout("exam")}>Like a school exam (cyclic test or term exam)</button>
              </div>
              {layout === "exam" && (
                <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-3">
                  {!subject || layouts.length === 0 ? (
                    <p className="text-sm text-slate-600">Choose a subject above to see its exam layouts.</p>
                  ) : (
                    <>
                      <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Exam layout">
                        {layouts.map((l) => (
                          <button key={l.id} type="button" role="radio" aria-checked={chosenLayout?.id === l.id} className={pill(chosenLayout?.id === l.id)} onClick={() => useLayout(l)}>
                            {l.name}: {l.total_marks} marks, {l.duration}
                          </button>
                        ))}
                      </div>
                      <p className="mt-2 text-xs text-slate-600">Set out like the school papers you uploaded: the same sections, the share of marks for each kind of question and, in language papers, reading, grammar, writing and literature. You can still change any section.</p>
                    </>
                  )}
                </div>
              )}
              {layout === "template" && <TemplateUpload template={template} onRead={useTemplate} onClear={() => setTemplate(null)} />}

              {(layout === "custom" || (layout === "template" && template) || (layout === "exam" && chosenLayout)) && (
                <SectionEditor
                  sections={sections} subject={current} chosenCount={chosen.length} available={available} heading={layout === "template" ? "Sections found in your old paper (change them if needed)" : layout === "exam" && chosenLayout ? `${chosenLayout.name} sections (change them if needed)` : "Sections"}
                  addable={addable} onAdd={addSection} onPatch={patch} onMove={move} onRemove={(key) => setSections((all) => all.filter((s) => s.key !== key))}
                  summary={`About ${asked} questions, around ${marks} marks${layout === "template" && template ? ` (your old paper: ${template.total_marks} marks)` : layout === "exam" && chosenLayout ? ` (${chosenLayout.name}: ${chosenLayout.total_marks} marks)` : ""}. Questions worth other marks may be used if there are not enough that match.`}
                />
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
                  <TextField key={chosenLayout?.id ?? "d"} name="duration" label="Time allowed" optional defaultValue={chosenLayout?.duration ?? ""} placeholder="1 hour 30 minutes" maxLength={40} />
                </div>
                <label htmlFor="instructions" className="mt-1 block text-sm font-medium text-slate-800">Instructions <span className="font-normal text-slate-500">(one per line; leave empty for the usual ones)</span></label>
                <textarea id="instructions" name="instructions" rows={3} maxLength={1200} className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
              </details>
              {fields.sections && <Alert tone="error" className="mt-3">{fields.sections}</Alert>}
                </div>
              )}

              <Button type="submit" loading={busy} disabled={picked.size === 0 || asked === 0 || sections.length === 0 || (layout === "template" && !template) || (layout === "exam" && !chosenLayout)} className="mt-5">Make a practice test</Button>
            </>
          ) : (
            <p className="mt-4 text-sm text-slate-500">Choose a subject to see its chapters.</p>
          )}
        </form>
      </Card>

      <AssignedOverview refresh={recent.length} />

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
                    <Button variant="secondary" className="!px-3 !py-1.5" onClick={() => open(r.id)}><FileText className="h-4 w-4" aria-hidden /> Open and give it</Button>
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
          {result.needs_subject && <Alert tone="warning">That syllabus names only chapter numbers. Choose the subject above first, then find the chapters again.</Alert>}
          {(result.subject_unclear?.length ?? 0) > 0 && <Alert tone="warning">That fits {result.subject_unclear!.map((u) => u.subject_name).join(" and ")} equally well, so no chapters were picked. Choose the subject above, then find the chapters again.</Alert>}
          {result.matched.length === 0
            ? (!result.needs_subject && !(result.subject_unclear?.length) ? <Alert tone="warning">Nothing in that syllabus matched a chapter{subject ? " of this subject" : ""}. Tick chapters yourself below.</Alert> : null)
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

function TestPreview({ paper, children, onClose, onDelete }: { paper: Paper; children: Child[]; onClose: () => void; onDelete: () => void }) {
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
      {paper.layout && (
        <p className="mt-2 text-sm text-slate-700">
          Set out like <span className="font-medium">{paper.layout.name}</span> ({paper.layout.total_marks} marks):{" "}
          <Badge tone={paper.layout.similarity >= 80 ? "emerald" : "amber"}>{paper.layout.similarity}% alike</Badge>
        </p>
      )}
      {paper.warnings.map((w) => <Alert key={w} tone="warning" className="mt-3">{w}</Alert>)}
      <AssignPanel key={paper.id} paper={paper} children={children} />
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


/** The sections of the test: add, remove, reorder and customise each one. */
function SectionEditor({
  sections, subject, chosenCount, available, heading, addable, onAdd, onPatch, onMove, onRemove, summary,
}: {
  sections: Sec[]; subject: PaperBank["subjects"][number] | null; chosenCount: number; available: (g: QGroup) => number; heading: string;
  addable: { value: string; label: string }[]; onAdd: (v: string) => void; onPatch: (key: number, p: Partial<Sec>) => void;
  onMove: (key: number, by: number) => void; onRemove: (key: number) => void; summary: string;
}) {
  const [adding, setAdding] = useState("");
  const small = "block w-20 rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30";
  return (
    <div className="mt-4">
      <p className="mb-2 text-sm font-medium text-slate-900">{heading}</p>
      {sections.length === 0 && <Alert tone="info" className="mb-2">There are no sections yet. Add one below.</Alert>}
      <ol className="space-y-3">
        {sections.map((s, i) => {
          const label = s.kind === "bank" ? KIND_NAME[s.group!] : KIND_NAME[s.kind];
          const need = s.kind === "bank" && s.group ? s.count : 0;
          const short = chosenCount > 0 && s.kind === "bank" && s.group && available(s.group) < need;
          return (
            <li key={s.key} className="rounded-lg border border-slate-200 bg-white p-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-semibold text-slate-900">Section {String.fromCharCode(65 + i)}: {label}</span>
                <span className="ml-auto flex items-center gap-1">
                  <Button type="button" variant="ghost" className="!px-2 !py-1" disabled={i === 0} onClick={() => onMove(s.key, -1)} aria-label={`Move section ${i + 1} up`}><ArrowUp className="h-4 w-4" aria-hidden /></Button>
                  <Button type="button" variant="ghost" className="!px-2 !py-1" disabled={i === sections.length - 1} onClick={() => onMove(s.key, 1)} aria-label={`Move section ${i + 1} down`}><ArrowDown className="h-4 w-4" aria-hidden /></Button>
                  <Button type="button" variant="ghost" className="!px-2 !py-1 !text-rose-700" onClick={() => onRemove(s.key)} aria-label={`Remove section ${i + 1}`}><X className="h-4 w-4" aria-hidden /></Button>
                </span>
              </div>
              <div className="mt-2 flex flex-wrap items-end gap-x-4 gap-y-2">
                {s.themes && s.themes.length > 0 && (
                  <p className="basis-full text-xs text-slate-500">Questions on: {s.themes.slice(0, 8).join(", ")}{s.themes.length > 8 ? ` and ${s.themes.length - 8} more` : ""}</p>
                )}
                <label className="text-xs font-medium text-slate-600">Heading in the paper
                  <input className="mt-1 block w-56 rounded-lg border border-slate-300 px-2 py-1.5 text-sm text-slate-900" value={s.title} maxLength={80} placeholder={label}
                    onChange={(e) => onPatch(s.key, { title: e.target.value })} /></label>
                {s.kind === "writing" && (
                  <label className="text-xs font-medium text-slate-600">Kind of writing
                    <select className="mt-1 block rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-900" value={s.topic} onChange={(e) => onPatch(s.key, { topic: e.target.value })}>
                      <option value="">Any</option>
                      {(subject?.writing_topics ?? []).map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
                    </select></label>
                )}
                {s.kind !== "own" && (
                  <label className="text-xs font-medium text-slate-600">{s.kind === "passage" ? "How many passages" : s.kind === "bank" ? "How many questions" : "How many tasks"}
                    <input type="number" min={0} max={s.kind === "bank" ? 80 : 10} className={clsx(small, "mt-1")} value={s.count}
                      onChange={(e) => onPatch(s.key, { count: Math.max(0, Number(e.target.value) || 0) })} /></label>
                )}
                {s.kind !== "passage" && (
                  <label className="text-xs font-medium text-slate-600">Marks each
                    <input type="number" min={0.5} step={0.5} max={50} className={clsx(small, "mt-1")} value={s.marks}
                      onChange={(e) => onPatch(s.key, { marks: Math.max(0.5, Number(e.target.value) || 1) })} /></label>
                )}
                {s.kind === "bank" && s.group && chosenCount > 0 && (
                  <span className={clsx("pb-2 text-xs", short ? "font-semibold text-amber-700" : "text-slate-500")}>{available(s.group)} available</span>
                )}
              </div>
              {s.kind === "own" && (
                <label className="mt-2 block text-xs font-medium text-slate-600">Your questions, one on each line
                  <textarea rows={4} maxLength={6000} className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900" value={s.text}
                    onChange={(e) => onPatch(s.key, { text: e.target.value })} placeholder={"Describe the place where you live.\nWhy do we need rules in a school?"} /></label>
              )}
              {s.kind === "passage" && <p className="mt-1 text-xs text-slate-500">Each passage comes with its own questions (about 5 marks).</p>}
              {(s.kind === "map" || s.kind === "diagram") && <p className="mt-1 text-xs text-slate-500">{s.kind === "map" ? "Map work follows the chosen chapters. The student marks places on an outline map." : "Diagrams follow the chosen chapters. A blank box is left to draw in."}</p>}
            </li>
          );
        })}
      </ol>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <label className="sr-only" htmlFor="add-section">Add a section</label>
        <select id="add-section" className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900" value={adding}
          onChange={(e) => { onAdd(e.target.value); setAdding(""); }}>
          <option value="">+ Add a section…</option>
          {addable.map((a) => <option key={a.value} value={a.value}>{a.label}</option>)}
        </select>
      </div>
      <p className="mt-2 text-xs text-slate-600">{summary}</p>
    </div>
  );
}

/** Give a test to one or more children, with the date and time to finish it by. They are alerted. */
function AssignPanel({ paper, children }: { paper: Paper; children: Child[] }) {
  const [ids, setIds] = useState<Set<number>>(new Set([paper.student_id]));
  const [due, setDue] = useState(defaultDue());
  const [note, setNote] = useState("");
  const [list, setList] = useState<Assignment[]>([]);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [fields, setFields] = useState<Record<string, string>>({});
  const load = useCallback(() => api.get<Assignment[]>(`/parent/papers/${paper.id}/assignments`).then(setList).catch(() => undefined), [paper.id]);
  useEffect(() => { load(); }, [load]);

  async function assign() {
    setBusy(true); setError(""); setFields({}); setWarnings([]);
    try {
      const r = await api.post<{ assignments: Assignment[]; warnings: string[] }>(`/parent/papers/${paper.id}/assign`, { student_ids: [...ids], due_at: due, note });
      setList(r.assignments); setWarnings(r.warnings);
    } catch (e) {
      if (e instanceof ApiError) { setError(e.message); setFields(e.fields); } else setError("Couldn't give the test.");
    } finally { setBusy(false); }
  }
  async function cancel(studentId: number) {
    await api.delete(`/parent/papers/${paper.id}/assignments/${studentId}`).catch(() => undefined);
    load();
  }

  return (
    <div className="mt-4 rounded-lg border border-indigo-200 bg-indigo-50/40 p-4" aria-label="Give this test to a child">
      <p className="flex items-center gap-2 text-sm font-semibold text-slate-900"><CalendarClock className="h-4 w-4 text-indigo-600" aria-hidden /> Give this test to a child</p>
      <p className="mt-1 text-xs text-slate-600">The child sees it in their Study plan, gets an alert, and has it on their list until they mark it done. You are told if it is late.</p>
      <div className="mt-2 flex flex-wrap gap-3">
        {children.map((c) => (
          <label key={c.id} className="flex items-center gap-2 text-sm text-slate-800">
            <input type="checkbox" className="h-4 w-4 rounded border-slate-300" checked={ids.has(c.id)}
              onChange={() => setIds((p) => { const n = new Set(p); if (n.has(c.id)) n.delete(c.id); else n.add(c.id); return n; })} />
            {c.first_name}
          </label>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <label className="text-xs font-medium text-slate-600">Finish by (date and time)
          <input type="datetime-local" value={due} onChange={(e) => setDue(e.target.value)}
            className={clsx("mt-1 block rounded-lg border bg-white px-3 py-1.5 text-sm text-slate-900", fields.due_at ? "border-rose-400" : "border-slate-300")} /></label>
        <label className="min-w-0 flex-1 text-xs font-medium text-slate-600">Note for the child (optional)
          <input value={note} maxLength={300} onChange={(e) => setNote(e.target.value)} placeholder="Try it without the book first"
            className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900" /></label>
        <Button type="button" onClick={assign} loading={busy} disabled={ids.size === 0 || !due}>Give the test</Button>
      </div>
      {error && <Alert tone="error" className="mt-2">{error}</Alert>}
      {warnings.map((w) => <Alert key={w} tone="warning" className="mt-2">{w}</Alert>)}
      {list.length > 0 && (
        <ul className="mt-3 space-y-1 text-sm">
          {list.map((a) => (
            <li key={a.id} className="flex flex-wrap items-center gap-2">
              <span className="font-medium text-slate-900">{a.child}</span>
              <span className="text-slate-600">finish by {a.due_label}</span>
              <Badge tone={a.status === "done" ? "emerald" : a.overdue ? "rose" : "amber"}>{a.status === "done" ? "Done" : a.overdue ? "Overdue" : "To do"}</Badge>
              {a.status !== "done" && <Button type="button" variant="ghost" className="!px-2 !py-0.5 text-xs !text-rose-700" onClick={() => cancel(a.student_id)}>Take it back</Button>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Every test given to a child, with whether it is done. */
function AssignedOverview({ refresh }: { refresh: number }) {
  const [rows, setRows] = useState<Assignment[]>([]);
  const [marking, setMarking] = useState<number | null>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => { api.get<Assignment[]>("/parent/assignments").then(setRows).catch(() => undefined); }, [refresh, tick]);
  if (rows.length === 0) return null;
  return (
    <>
      <SectionTitle hint="What you have given your children, and whether it is done">Given to children</SectionTitle>
      <ul className="space-y-2">
        {rows.slice(0, 12).map((a) => (
          <li key={a.id}>
            <Card className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="font-medium text-slate-900">{a.title}</p>
                <p className="text-xs text-slate-500">{a.child} · finish by {a.due_label}{a.done_at ? ` · done ${a.done_at.slice(0, 10)}` : ""}</p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone={a.submission === "marked" ? "emerald" : a.submission === "submitted" ? "indigo" : a.status === "done" ? "emerald" : a.overdue ? "rose" : "amber"}>
                  {a.submission === "marked" ? `Marked ${a.awarded}/${a.total_marks}` : a.submission === "submitted" ? "Answers handed in" : a.status === "done" ? "Done" : a.overdue ? "Overdue" : "To do"}</Badge>
                <Button variant="secondary" className="!px-3 !py-1 text-xs" onClick={() => setMarking(marking === a.id ? null : a.id)}>
                  {marking === a.id ? "Close" : a.submission === "marked" ? "See marks" : "Mark this test"}</Button>
              </div>
            </Card>
            {marking === a.id && <div className="mt-2"><TestMarking assignmentId={a.id} onChanged={() => setTick((t) => t + 1)} /></div>}
          </li>
        ))}
      </ul>
    </>
  );
}
