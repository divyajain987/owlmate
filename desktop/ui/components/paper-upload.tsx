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
 * Upload files and/or camera pictures with the grade, subject and (for a paper or worksheet) its year,
 * exam, school and marks. Several files or pictures become the pages of one paper: they share a group id
 * and are numbered in order. The owner and parents use this same form.
 */
export function PaperUploadForm({
  endpoint, kinds, defaultKind, grades = GRADES, requireClass, onUploaded,
}: {
  endpoint: string;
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
  const form = useRef<HTMLFormElement>(null);
  const files = useRef<HTMLInputElement>(null);
  const isPaper = kind === "question_paper" || kind === "worksheet";

  async function submit(ev: React.FormEvent<HTMLFormElement>) {
    ev.preventDefault();
    setError("");
    setFields({});
    const chosen = Array.from(files.current?.files ?? []);
    const list = [...chosen.map((f) => ({ f, via: "upload" })), ...photos.map((f) => ({ f, via: "camera" }))];
    if (!list.length) { setError("Choose a file or take a picture first."); return; }
    const base = new FormData(ev.currentTarget);
    base.delete("file");
    const batch = list.length > 1 || photos.length ? randomHex() : "";
    const title = String(base.get("title") ?? "").trim();
    const done: Source[] = [];
    try {
      for (let i = 0; i < list.length; i++) {
        setBusy(`Sending ${i + 1} of ${list.length}…`);
        const fd = new FormData();
        base.forEach((v, k) => fd.append(k, v));
        fd.set("file", list[i].f);
        fd.set("via", list[i].via);
        if (batch) { fd.set("capture_batch", batch); fd.set("page_no", String(i + 1)); }
        if (list.length > 1 && title) fd.set("title", `${title}, page ${i + 1}`);
        done.push(await api.upload<Source>(endpoint, fd));
      }
      form.current?.reset();
      setPhotos([]);
      setKind(defaultKind);
      onUploaded(done);
    } catch (e) {
      const where = list.length > 1 ? ` (file ${done.length + 1} of ${list.length}: ${list[done.length].f.name})` : "";
      if (e instanceof ApiError) { setError(`${e.message}${where}`); setFields(e.fields); }
      else setError("Couldn't upload that.");
      if (done.length) onUploaded(done);
    } finally {
      setBusy("");
    }
  }

  return (
    <form ref={form} noValidate onSubmit={submit}>
      <div className="mb-4">
        <label htmlFor="paper-files" className="mb-1 block text-sm font-medium text-slate-800">Files</label>
        <input id="paper-files" ref={files} name="file" type="file" multiple accept=".pdf,.png,.jpg,.jpeg,.txt,application/pdf,image/png,image/jpeg,text/plain"
          aria-invalid={fields.file ? true : undefined}
          className="block w-full text-sm text-slate-700 file:mr-3 file:rounded-lg file:border-0 file:bg-slate-100 file:px-3 file:py-2 file:text-sm file:font-semibold hover:file:bg-slate-200" />
        <p className="mt-1 text-xs text-slate-500">PDF, PNG, JPG or text. Several files are kept together as the pages of one paper.</p>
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
      <TextField name="notes" label="Notes" optional error={fields.notes} />
      {error && <Alert tone="error" className="mb-4">{error}</Alert>}
      <Button type="submit" loading={Boolean(busy)}>{busy || "Upload"}</Button>
    </form>
  );
}
