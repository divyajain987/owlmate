"use client";

import { useEffect, useRef, useState } from "react";
import { Download, ExternalLink, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { formValues, useSubmit } from "@/lib/forms";
import { PaperUploadForm } from "@/components/paper-upload";
import { KnowledgeButton, reading } from "@/components/knowledge";
import type { Source, SourceStatus } from "@/lib/types";
import {
  Alert, Badge, Button, Card, EmptyState, FormError, Loading, PageHeader, SectionTitle, SelectField, TextField,
} from "@/components/ui";

const KINDS: [string, string][] = [
  ["textbook", "Textbook"], ["question_paper", "Previous-year or question paper"], ["worksheet", "Worksheet"], ["notes", "Notes"],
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
  const linkForm = useSubmit();
  const linkRef = useRef<HTMLFormElement>(null);

  const reload = () => api.get<Source[]>("/admin/library").then(setItems).catch((e) => setError(e.message));
  useEffect(() => { reload(); }, []);
  // While something is being read, check again every few seconds.
  useEffect(() => {
    if (!items?.some(reading)) return;
    const t = setInterval(() => { reload(); }, 3000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items]);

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
          <h2 className="mb-1 font-semibold text-slate-900">Upload files or take pictures</h2>
          <p className="mb-4 text-xs text-slate-500">PDF, PNG, JPG or plain text, up to 60 MB each, or a zip of them (up to 200 files). You can choose several files at once. The file's real type is checked, not just its name. Choose the grade and subject so it can be found later.</p>
          <PaperUploadForm
            endpoint="/admin/library/files"
            zipEndpoint="/admin/library/zip"
            kinds={KINDS}
            defaultKind="textbook"
            requireClass={false}
            onUploaded={async (items) => {
              setNotice(items.length === 1 ? `“${items[0].title}” added. ${STATUS[items[0].status].label}.` : `${items.length} files added.`);
              await reload();
            }}
          />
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
                    {it.via === "camera" && <Badge>Camera{it.page_no ? `, page ${it.page_no}` : ""}</Badge>}
                    {it.from_parent && <Badge tone="amber">Shared by {it.from_parent}</Badge>}
                    {it.make_layout && <Badge tone={it.layout ? "emerald" : "slate"}>{it.layout ? `Layout kept: ${it.layout.total_marks} marks` : "Layout: waiting to be read"}</Badge>}
                  </p>
                  {(it.exam_year || it.exam_name || it.school || it.total_marks || it.has_answer_key !== null) && (
                    <p className="mt-1 text-xs text-slate-600">
                      {[it.exam_name, it.exam_year, it.school, it.total_marks ? `${it.total_marks} marks` : null,
                        it.has_answer_key === null ? null : it.has_answer_key ? "answers included" : "no answers"]
                        .filter(Boolean).join(" · ")}
                    </p>
                  )}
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
                <KnowledgeButton item={it} onChanged={reload} />
              </Card>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
