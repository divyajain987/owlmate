"use client";

import { useCallback, useEffect, useState } from "react";
import { Eye, EyeOff, FileImage, Upload } from "lucide-react";
import { api } from "@/lib/api";
import type { MarkingData } from "@/lib/types";
import { Alert, Badge, Button, Card } from "@/components/ui";

/** A parent marks a child's handwritten test: sees the pages and (on request) the answer key, enters the marks for each question. */
export function TestMarking({ assignmentId, onChanged }: { assignmentId: number; onChanged?: () => void }) {
  const [data, setData] = useState<MarkingData | null>(null);
  const [marks, setMarks] = useState<Record<string, string>>({});
  const [showKey, setShowKey] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [learnOk, setLearnOk] = useState(false);
  const [chapters, setChapters] = useState<Record<string, string>>({});  // the chapter chosen for a question outside the bank

  const load = useCallback(async () => {
    try {
      const d = await api.get<MarkingData>(`/parent/assignments/${assignmentId}/marking`);
      setData(d);
      setMarks(Object.fromEntries(d.questions.map((q) => [q.id, q.awarded === null ? "" : String(q.awarded)])));
      setChapters(Object.fromEntries(d.questions.filter((q) => !q.in_bank && q.chapter_key).map((q) => [q.id, q.chapter_key as string])));
    } catch (e) { setError(e instanceof Error ? e.message : "Couldn't open this test."); }
  }, [assignmentId]);
  useEffect(() => { load(); }, [load]);

  if (!data) return error ? <Alert tone="error">{error}</Alert> : <p className="text-sm text-slate-500">Opening…</p>;
  const total = data.questions.reduce((n, q) => n + (parseFloat(marks[q.id] ?? "") || 0), 0);
  const filled = data.questions.filter((q) => (marks[q.id] ?? "") !== "").length;
  const marked = data.submission?.status === "marked";

  async function save(finish: boolean) {
    if (!data) return;
    setBusy(true); setError(""); setSaved("");
    try {
      const body = { marks: data.questions.filter((q) => (marks[q.id] ?? "") !== "").map((q) => ({ question_id: q.id, awarded: parseFloat(marks[q.id]), ...(q.in_bank || !chapters[q.id] ? {} : { chapter_key: chapters[q.id] }) })), finish };
      await api.put(`/parent/assignments/${assignmentId}/marks`, body);
      setSaved(finish || marked ? "Marked. The child can see the result." : "Draft saved.");
      await load(); onChanged?.();
    } catch (e) { setError(e instanceof Error ? e.message : "Couldn't save the marks."); } finally { setBusy(false); }
  }
  async function send(path: string, files: FileList | null, extra?: Record<string, string>) {
    if (!files || files.length === 0) return;
    setBusy(true); setError(""); setSaved("");
    try {
      const fd = new FormData();
      Array.from(files).forEach((f) => fd.append("files", f));
      Object.entries(extra ?? {}).forEach(([k, v]) => fd.append(k, v));
      await api.upload(`/parent/assignments/${assignmentId}/${path}`, fd);
      setSaved("Added."); await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Couldn't add that file."); } finally { setBusy(false); }
  }

  const pages = data.files.filter((f) => f.kind === "answers");
  const sheets = data.files.filter((f) => f.kind === "marked");
  return (
    <Card className="border-indigo-200">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div><p className="font-semibold text-slate-900">Mark {data.child}&apos;s test: {data.title}</p>
          <p className="text-sm text-slate-600">{data.total_marks} marks · {filled} of {data.questions.length} questions marked</p></div>
        <div className="flex items-center gap-2">
          {marked && <Badge tone="emerald">Marked: {data.submission?.total_awarded} / {data.total_marks}</Badge>}
          <Button variant="secondary" onClick={() => setShowKey((v) => !v)}>{showKey ? <EyeOff className="h-4 w-4" aria-hidden /> : <Eye className="h-4 w-4" aria-hidden />} {showKey ? "Hide the answer key" : "Show the answer key"}</Button>
        </div>
      </div>

      <div className="mt-3">
        <p className="text-sm font-medium text-slate-800">The child&apos;s pages</p>
        {pages.length ? (
          <ul className="mt-1 flex flex-wrap gap-2 text-sm">
            {pages.map((f) => (
              <li key={f.id}><a className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2 py-1 text-indigo-700 hover:bg-slate-50" href={`/api/parent/submission-files/${f.id}`} target="_blank" rel="noreferrer">
                <FileImage className="h-4 w-4" aria-hidden /> {f.file_name}</a></li>
            ))}
          </ul>
        ) : <p className="text-sm text-slate-500">No pages added yet. You can still enter marks.</p>}
        <label className="mt-2 inline-flex cursor-pointer items-center gap-1 text-sm font-medium text-indigo-700 hover:underline">
          <Upload className="h-4 w-4" aria-hidden /> Add the child&apos;s pages
          <input type="file" multiple accept="image/*,application/pdf" capture="environment" className="sr-only" disabled={busy || marked}
            onChange={(e) => { send("answer-sheet", e.target.files); e.target.value = ""; }} />
        </label>
      </div>

      <ol className="mt-4 space-y-3">
        {data.questions.map((q) => (
          <li key={q.id} className="rounded-lg border border-slate-200 bg-white p-3">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0 flex-1">
                <p className="text-xs text-slate-500">{q.section}{q.sub_topic ? ` · ${q.sub_topic}` : ""}</p>
                <p className="text-sm text-slate-900"><span className="font-semibold">Q{q.number}.</span> {q.stem}</p>
              </div>
              <label className="text-xs font-medium text-slate-600">Marks (out of {q.marks})
                <input type="number" inputMode="decimal" min={0} max={q.marks} step={0.5} value={marks[q.id] ?? ""}
                  onChange={(e) => setMarks((m) => ({ ...m, [q.id]: e.target.value }))}
                  className="mt-1 block w-24 rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-900" />
              </label>
            </div>
            {!q.in_bank && (
              <label className="mt-2 block text-xs font-medium text-slate-600">Counts towards (for the progress report)
                <select value={chapters[q.id] ?? ""} onChange={(e) => setChapters((c) => ({ ...c, [q.id]: e.target.value }))}
                  className="mt-1 block w-full max-w-md rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-900">
                  <option value="">Only the test score</option>
                  {data.chapters.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
                </select>
              </label>
            )}
            {showKey && (
              <div className="mt-2 rounded-md bg-emerald-50 p-2 text-sm text-emerald-950">
                <p><span className="font-semibold">Answer:</span> {q.answer || "No single right answer; mark the points below."}</p>
                {Array.isArray(q.rubric) && q.rubric.length > 0 && (
                  <ul className="ml-4 mt-1 list-disc text-xs text-emerald-900">
                    {q.rubric.map((r, i) => <li key={i}>{typeof r === "string" ? r : JSON.stringify(r)}</li>)}
                  </ul>
                )}
              </div>
            )}
          </li>
        ))}
      </ol>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm font-semibold text-slate-900">Total: {total} / {data.total_marks}</p>
        <div className="flex gap-2">
          {!marked && <Button variant="secondary" loading={busy} onClick={() => save(false)}>Save draft</Button>}
          <Button loading={busy} disabled={filled < data.questions.length} onClick={() => save(true)}>{marked ? "Save the changes" : "Finish marking"}</Button>
        </div>
      </div>
      {error && <Alert tone="error" className="mt-2">{error}</Alert>}
      {saved && <Alert tone="success" className="mt-2">{saved}</Alert>}

      <div className="mt-4 border-t border-slate-100 pt-3">
        <p className="text-sm font-medium text-slate-800">Marked sheet (optional)</p>
        <p className="text-xs text-slate-600">Photograph the sheet with your marks on it. OwlMate keeps it to learn how you grade, for the later AI marking. It is not used for anything else.</p>
        <label className="mt-2 flex items-start gap-2 text-sm text-slate-800">
          <input type="checkbox" checked={learnOk} onChange={(e) => setLearnOk(e.target.checked)} className="mt-1" />
          I allow OwlMate to learn from this marked sheet.
        </label>
        <label className={"mt-2 inline-flex items-center gap-1 text-sm font-medium " + (learnOk ? "cursor-pointer text-indigo-700 hover:underline" : "cursor-not-allowed text-slate-400")}>
          <Upload className="h-4 w-4" aria-hidden /> Upload the marked sheet
          <input type="file" multiple accept="image/*,application/pdf" capture="environment" className="sr-only" disabled={busy || !learnOk}
            onChange={(e) => { send("marked-sheet", e.target.files, { learn_ok: "true" }); e.target.value = ""; }} />
        </label>
        {sheets.length > 0 && <p className="mt-1 text-xs text-slate-600">{sheets.length} marked sheet{sheets.length === 1 ? "" : "s"} kept.</p>}
      </div>
    </Card>
  );
}
