"use client";

import { useEffect, useRef, useState } from "react";
import { Download, ExternalLink, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { formValues, useSubmit } from "@/lib/forms";
import type { Source, SourceStatus } from "@/lib/types";
import {
  Alert, Badge, Button, Card, EmptyState, FormError, Loading, PageHeader, SectionTitle, SelectField, TextField,
} from "@/components/ui";

const KINDS: [string, string][] = [
  ["textbook", "Textbook"], ["question_paper", "Question paper"], ["worksheet", "Worksheet"], ["notes", "Notes"],
];
const SUBJECTS: [string, string][] = [
  ["social-science", "Social Science"], ["science", "Science"], ["maths", "Maths"],
  ["english", "English"], ["hindi", "Hindi"], ["sanskrit", "Sanskrit"],
];
const GRADES: [string, string][] = Array.from({ length: 12 }, (_, i) => [String(i + 1), `Grade ${i + 1}`]);

const STATUS: Record<SourceStatus, { label: string; tone: "emerald" | "amber" | "rose" | "slate" }> = {
  text_ready: { label: "Text ready", tone: "emerald" },
  needs_ocr: { label: "Scanned: needs OCR", tone: "amber" },
  unreadable: { label: "Couldn't read", tone: "rose" },
  link_saved: { label: "Link saved", tone: "slate" },
};

const size = (b: number | null) => (b === null ? "" : b < 1024 * 1024 ? `${Math.max(1, Math.round(b / 1024))} KB` : `${(b / 1024 / 1024).toFixed(1)} MB`);

function ClassFields({ fields }: { fields: Record<string, string> }) {
  return (
    <div className="grid gap-x-4 sm:grid-cols-3">
      <SelectField name="subject" label="Subject" options={SUBJECTS} optional error={fields.subject} />
      <SelectField name="grade" label="Grade" options={GRADES} optional error={fields.grade} />
      <TextField name="chapter_no" label="Chapter number" type="number" min={1} optional error={fields.chapter_no} />
    </div>
  );
}

export default function LibraryPage() {
  const [items, setItems] = useState<Source[] | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [confirming, setConfirming] = useState<number | null>(null);
  const fileForm = useSubmit();
  const linkForm = useSubmit();
  const fileRef = useRef<HTMLFormElement>(null);
  const linkRef = useRef<HTMLFormElement>(null);

  const reload = () => api.get<Source[]>("/admin/library").then(setItems).catch((e) => setError(e.message));
  useEffect(() => { reload(); }, []);

  async function remove(id: number) {
    setError("");
    try {
      await api.delete(`/admin/library/${id}`);
      setConfirming(null);
      setNotice("Removed from the library.");
      await reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't remove that.");
    }
  }

  if (!items && error) return <Alert tone="error">{error}</Alert>;
  if (!items) return <Loading />;

  return (
    <>
      <PageHeader
        title="Content library"
        description="Add textbooks, question papers, worksheets, notes and links. Files stay on this computer, in a folder that is never uploaded to GitHub."
      />
      {notice && <Alert tone="success" className="mb-4">{notice}</Alert>}
      {error && <Alert tone="error" className="mb-4">{error}</Alert>}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-1 font-semibold text-slate-900">Upload a file</h2>
          <p className="mb-4 text-xs text-slate-500">PDF, PNG, JPG or plain text, up to 60 MB. The file's real type is checked, not just its name.</p>
          <form ref={fileRef} noValidate onSubmit={(ev) => {
            ev.preventDefault();
            const data = new FormData(ev.currentTarget);
            setNotice("");
            fileForm.submit(async () => {
              const item = await api.upload<Source>("/admin/library/files", data);
              fileRef.current?.reset();
              setNotice(`“${item.title}” added. ${STATUS[item.status].label}.`);
              await reload();
            });
          }}>
            <div className="mb-4">
              <label htmlFor="file" className="mb-1 block text-sm font-medium text-slate-800">File</label>
              <input id="file" name="file" type="file" required accept=".pdf,.png,.jpg,.jpeg,.txt,application/pdf,image/png,image/jpeg,text/plain"
                     aria-invalid={fileForm.fields.file ? true : undefined}
                     className="block w-full text-sm text-slate-700 file:mr-3 file:rounded-lg file:border-0 file:bg-slate-100 file:px-3 file:py-2 file:text-sm file:font-semibold hover:file:bg-slate-200" />
              {fileForm.fields.file && <p role="alert" className="mt-1 text-xs font-medium text-rose-600">{fileForm.fields.file}</p>}
            </div>
            <SelectField name="kind" label="What is it?" options={KINDS} defaultValue="textbook" required error={fileForm.fields.kind} />
            <TextField name="title" label="Title" optional error={fileForm.fields.title} hint="Leave blank to use the file name." />
            <ClassFields fields={fileForm.fields} />
            <TextField name="notes" label="Notes" optional error={fileForm.fields.notes} />
            <FormError message={fileForm.message} fields={fileForm.fields} />
            <Button type="submit" loading={fileForm.busy}>Upload</Button>
          </form>
        </Card>

        <Card>
          <h2 className="mb-1 font-semibold text-slate-900">Save a link</h2>
          <p className="mb-4 text-xs text-slate-500">Links are only saved, not opened or downloaded by the app.</p>
          <form ref={linkRef} noValidate onSubmit={(ev) => {
            const v = formValues(ev);
            setNotice("");
            linkForm.submit(async () => {
              const item = await api.post<Source>("/admin/library/links", {
                title: v.title, url: v.url, notes: v.notes,
                subject: v.subject || null, grade: v.grade ? Number(v.grade) : null, chapter_no: v.chapter_no ? Number(v.chapter_no) : null,
              });
              linkRef.current?.reset();
              setNotice(`Link “${item.title}” saved.`);
              await reload();
            });
          }}>
            <TextField name="title" label="Title" required error={linkForm.fields.title} />
            <TextField name="url" label="Web address" type="url" placeholder="https://" required error={linkForm.fields.url} />
            <ClassFields fields={linkForm.fields} />
            <TextField name="notes" label="Notes" optional error={linkForm.fields.notes} />
            <FormError message={linkForm.message} fields={linkForm.fields} />
            <Button type="submit" loading={linkForm.busy}>Save link</Button>
          </form>
        </Card>
      </div>

      <SectionTitle hint={`${items.length} item${items.length === 1 ? "" : "s"}`}>In the library</SectionTitle>
      {items.length === 0 ? (
        <EmptyState title="Nothing here yet">Upload a book or question paper, or save a link, to start.</EmptyState>
      ) : (
        <ul className="space-y-3">
          {items.map((it) => (
            <li key={it.id}>
              <Card className="flex flex-wrap items-start justify-between gap-3 !p-4">
                <div className="min-w-0">
                  <p className="font-medium text-slate-900">{it.title}</p>
                  <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-600">
                    <Badge tone="indigo">{it.kind_name}</Badge>
                    <Badge tone={STATUS[it.status].tone}>{STATUS[it.status].label}</Badge>
                    {it.subject_name && <span>{it.subject_name}</span>}
                    {it.grade && <span>Grade {it.grade}</span>}
                    {it.chapter_no && <span>Chapter {it.chapter_no}</span>}
                    {it.pages ? <span>{it.pages} page{it.pages === 1 ? "" : "s"}</span> : null}
                    {it.bytes ? <span>{size(it.bytes)}</span> : null}
                  </p>
                  {it.file_name && <p className="mt-1 truncate text-xs text-slate-500">{it.file_name}</p>}
                  {it.url && <p className="mt-1 break-all text-xs text-slate-500">{it.url}</p>}
                  {it.notes && <p className="mt-1 text-sm text-slate-600">{it.notes}</p>}
                </div>
                <div className="flex items-center gap-2">
                  {it.file_name && (
                    <a className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100"
                       href={`/api/admin/library/${it.id}/file`}><Download className="h-4 w-4" aria-hidden /> Download</a>
                  )}
                  {it.url && (
                    <a className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100"
                       href={it.url} target="_blank" rel="noopener noreferrer"><ExternalLink className="h-4 w-4" aria-hidden /> Open</a>
                  )}
                  {confirming === it.id ? (
                    <>
                      <Button variant="danger" onClick={() => remove(it.id)}>Yes, delete</Button>
                      <Button variant="ghost" onClick={() => setConfirming(null)}>Keep</Button>
                    </>
                  ) : (
                    <Button variant="ghost" className="!text-rose-700" onClick={() => setConfirming(it.id)}>
                      <Trash2 className="h-4 w-4" aria-hidden /> Delete
                    </Button>
                  )}
                </div>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
