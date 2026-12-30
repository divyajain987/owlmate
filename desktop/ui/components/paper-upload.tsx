"use client";

import { useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Source } from "@/lib/types";
import { Alert, Button, SelectField, TextField } from "./ui";
import { CameraCapture } from "./camera";

export const SUBJECTS: [string, string][] = [
  ["social-science", "Social Science"], ["science", "Science"], ["maths", "Maths"],
  ["english", "English"], ["hindi", "Hindi"], ["sanskrit", "Sanskrit"],
];
export const GRADES: [string, string][] = Array.from({ length: 12 }, (_, i) => [String(i + 1), `Grade ${i + 1}`]);

const randomHex = () => Array.from(crypto.getRandomValues(new Uint8Array(8)), (b) => b.toString(16).padStart(2, "0")).join("");

/**
 * Upload files, zip files and/or camera pictures with the grade, subject and (for a paper or worksheet)
 * its year, exam, school and marks. Several files are added one by one, each as its own item. A zip is
 * sent to the zip endpoint, where every file in it becomes its own item. Pictures taken with the camera
 * (and files, if "pages of one paper" is ticked) share a group id and are numbered in order.
 * The owner and parents use this same form.
 */
export function PaperUploadForm({
  endpoint, zipEndpoint, kinds, defaultKind, grades = GRADES, requireClass, onUploaded,
}: {
  endpoint: string;
  zipEndpoint: string;
  kinds: [string, string][];
  defaultKind: string;
  grades?: [string, string][];
  requireClass: boolean;
  onUploaded: (items: Source[]) => void;
}) {
  const [kind, setKind] = useState(defaultKind);
  const [photos, setPhotos] = useState<File[]>([]);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [fields, setFields] = useState<Record<string, string>>({});
  const [skipped, setSkipped] = useState<{ name: string; reason: string }[]>([]);
  const [onePaper, setOnePaper] = useState(false);
  const [picked, setPicked] = useState(0);
  const form = useRef<HTMLFormElement>(null);
  const files = useRef<HTMLInputElement>(null);
  const isPaper = kind === "question_paper" || kind === "worksheet";

  async function submit(ev: React.FormEvent<HTMLFormElement>) {
    ev.preventDefault();
    setError("");
    setFields({});
    setSkipped([]);
    const chosen = Array.from(files.current?.files ?? []);
    const isZip = (f: File) => /\.zip$/i.test(f.name) || f.type === "application/zip" || f.type === "application/x-zip-compressed";
    const list = [...chosen.map((f) => ({ f, via: "upload" })), ...photos.map((f) => ({ f, via: "camera" }))];
    if (!list.length) { setError("Choose a file or take a picture first."); return; }
    const base = new FormData(ev.currentTarget);
    base.delete("file");
    base.delete("one_paper");
    const title = String(base.get("title") ?? "").trim();
    // Pictures from the camera are pages of one paper; chosen files are only if the box is ticked.
    const cameraBatch = photos.length ? randomHex() : "";
    const filesBatch = onePaper && chosen.filter((f) => !isZip(f)).length > 1 ? randomHex() : "";
    let filePage = 0, photoPage = 0;
    const done: Source[] = [];
    const left: { name: string; reason: string }[] = [];
    let at = 0;
    try {
      for (; at < list.length; at++) {
        const { f, via } = list[at];
        setBusy(list.length > 1 ? `Sending ${at + 1} of ${list.length}…` : "Sending…");
        const fd = new FormData();
        base.forEach((v, k) => fd.append(k, v));
        fd.set("file", f);
        if (via === "upload" && isZip(f)) {
          const res = await api.upload<{ added: Source[]; skipped: { name: string; reason: string }[] }>(zipEndpoint, fd);
          done.push(...res.added);
          left.push(...res.skipped.map((s) => ({ name: `${f.name} → ${s.name}`, reason: s.reason })));
          continue;
        }
        fd.set("via", via);
        const batch = via === "camera" ? cameraBatch : filesBatch;
        if (batch) {
          const page = via === "camera" ? ++photoPage : ++filePage;
          fd.set("capture_batch", batch);
          fd.set("page_no", String(page));
          if (title) fd.set("title", `${title}, page ${page}`);
        } else if (title && list.length > 1) {
          fd.set("title", `${title}: ${f.name.replace(/\.[^.]+$/, "")}`);
        }
        done.push(await api.upload<Source>(endpoint, fd));
      }
      form.current?.reset();
      setPhotos([]);
      setPicked(0);
      setOnePaper(false);
      setKind(defaultKind);
      setSkipped(left);
      if (done.length) onUploaded(done);
      else if (left.length) setError("Nothing in that zip could be added.");
    } catch (e) {
      const where = list.length > 1 ? ` (file ${at + 1} of ${list.length}: ${list[at].f.name})` : "";
      if (e instanceof ApiError) { setError(`${e.message}${where}`); setFields(e.fields); }
      else setError("Couldn't upload that.");
      setSkipped(left);
      if (done.length) onUploaded(done);
    } finally {
      setBusy("");
    }
  }

  return (
    <form ref={form} noValidate onSubmit={submit}>
      <div className="mb-4">
        <label htmlFor="paper-files" className="mb-1 block text-sm font-medium text-slate-800">Files</label>
        <input id="paper-files" ref={files} name="file" type="file" multiple accept=".pdf,.png,.jpg,.jpeg,.txt,.zip,application/pdf,image/png,image/jpeg,text/plain,application/zip,application/x-zip-compressed"
          onChange={(e) => setPicked(e.target.files?.length ?? 0)}
          aria-invalid={fields.file ? true : undefined}
          className="block w-full text-sm text-slate-700 file:mr-3 file:rounded-lg file:border-0 file:bg-slate-100 file:px-3 file:py-2 file:text-sm file:font-semibold hover:file:bg-slate-200" />
        <p className="mt-1 text-xs text-slate-500">PDF, PNG, JPG or text, or a zip of them. Choose as many as you like: each file is added on its own.</p>
        {picked > 1 && (
          <label className="mt-2 flex items-start gap-2 text-xs text-slate-700">
            <input type="checkbox" name="one_paper" checked={onePaper} onChange={(e) => setOnePaper(e.target.checked)} className="mt-0.5 h-4 w-4 rounded border-slate-300" />
            <span>These files are the pages of one paper. Keep them together, in the order chosen.</span>
          </label>
        )}
        {fields.file && <p role="alert" className="mt-1 text-xs font-medium text-rose-600">{fields.file}</p>}
      </div>
      <div className="mb-4">
        <p className="mb-1 text-sm font-medium text-slate-800">Or take pictures</p>
        <CameraCapture photos={photos} onChange={setPhotos} />
      </div>

      <SelectField name="kind" label="What is it?" options={kinds} value={kind} onChange={(e) => setKind(e.target.value)} required error={fields.kind} />
      <TextField name="title" label="Title" optional error={fields.title} hint="Leave blank to use the file name. For example: Maths half-yearly 2025." />
      <div className="grid gap-x-4 sm:grid-cols-2">
        <SelectField name="grade" label="Grade" options={grades} optional={!requireClass} required={requireClass} error={fields.grade} />
        <SelectField name="subject" label="Subject" options={SUBJECTS} optional={!requireClass} required={requireClass} error={fields.subject} />
      </div>
      {isPaper && (
        <div className="grid gap-x-4 sm:grid-cols-2">
          <TextField name="exam_year" label="Year of the exam" type="number" min={1990} max={new Date().getFullYear() + 1} optional error={fields.exam_year} />
          <TextField name="exam_name" label="Which exam" placeholder="Half-yearly" optional error={fields.exam_name} />
          <TextField name="school" label="School" optional error={fields.school} />
          <TextField name="total_marks" label="Total marks" type="number" min={1} max={1000} optional error={fields.total_marks} />
          <SelectField name="has_answer_key" label="Does it include the answers or marking scheme?" optional options={[["yes", "Yes"], ["no", "No"]]} placeholder="Not sure" error={fields.has_answer_key} />
        </div>
      )}
      {isPaper && (
        <div className="mb-4 rounded-lg border border-indigo-200 bg-indigo-50 p-3">
          <label className="flex items-start gap-2 text-sm text-slate-800">
            <input type="checkbox" name="make_layout" value="yes" className="mt-0.5 h-4 w-4 rounded border-slate-300" />
            <span><span className="font-medium">Use this paper as a layout for practice tests.</span>{" "}
              Its sections, counts and marks are kept, so the Practice Test Generator can make a test set out like it (a cyclic test or a term exam).
              Only the layout is kept for this: the questions follow the usual rules for shared papers.</span>
          </label>
        </div>
      )}
      <TextField name="notes" label="Notes" optional error={fields.notes} />
      {error && <Alert tone="error" className="mb-4">{error}</Alert>}
      {skipped.length > 0 && (
        <Alert tone="warning" className="mb-4">
          <p className="font-medium">{skipped.length} file{skipped.length === 1 ? " was" : "s were"} left out:</p>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-xs">
            {skipped.slice(0, 12).map((s, i) => <li key={i}><span className="font-medium">{s.name}</span>: {s.reason}</li>)}
            {skipped.length > 12 && <li>…and {skipped.length - 12} more.</li>}
          </ul>
        </Alert>
      )}
      <Button type="submit" loading={Boolean(busy)}>{busy || "Upload"}</Button>
    </form>
  );
}
