"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { BookPlus } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { KbJob, Source } from "@/lib/types";
import { Alert, Badge, Button, SelectField, TextField } from "./ui";
import { GRADES, SUBJECTS } from "./paper-upload";

/** Is a reading job still going? The library page uses this to keep checking. */
export const reading = (it: Source) => it.knowledge?.status === "queued" || it.knowledge?.status === "running";

/**
 * The "Add to knowledge base" button on a library item, what it did last time, and the small form that asks the
 * owner to confirm before anything is sent to the AI.
 */
export function KnowledgeButton({ item, onChanged }: { item: Source; onChanged: () => Promise<void> | void }) {
  const [open, setOpen] = useState(false);
  const [ai, setAi] = useState<{ configured: boolean; model: string | null; max_pages: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [fields, setFields] = useState<Record<string, string>>({});
  const [confirm, setConfirm] = useState(false);
  const job: KbJob | null | undefined = item.knowledge;
  const isPdf = item.file_name?.toLowerCase().endsWith(".pdf") ?? false;
  const together = Boolean(item.capture_batch);

  useEffect(() => {
    if (open && !ai) api.get<{ configured: boolean; model: string | null; max_pages: number }>("/admin/ai/status").then(setAi).catch(() => setAi({ configured: false, model: null, max_pages: 0 }));
  }, [open, ai]);

  if (item.kind === "link") return null;

  async function start(ev: React.FormEvent<HTMLFormElement>) {
    ev.preventDefault();
    setError("");
    setFields({});
    const f = new FormData(ev.currentTarget);
    const num = (k: string) => (f.get(k) ? Number(f.get(k)) : undefined);
    setBusy(true);
    try {
      await api.post(`/admin/library/${item.id}/ingest`, {
        grade: item.grade ?? num("grade"), subject: item.subject ?? (String(f.get("subject") || "") || undefined),
        mode: String(f.get("mode") || "") || undefined, board: String(f.get("board") || "") || undefined, page_from: num("page_from"), page_to: num("page_to"), send_to_ai: confirm,
      });
      setOpen(false);
      setConfirm(false);
      await onChanged();
    } catch (e) {
      if (e instanceof ApiError) { setError(e.message); setFields(e.fields); } else setError("Couldn't start that.");
    } finally {
      setBusy(false);
    }
  }

  const c = job?.counts;
  return (
    <div className="mt-3 w-full border-t border-slate-100 pt-3">
      <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
        {job && (job.status === "queued" || job.status === "running") && (
          <span role="status" className="inline-flex items-center gap-2 text-indigo-700"><span className="h-2 w-2 animate-pulse rounded-full bg-indigo-600" />{job.step ?? "Starting"}…</span>
        )}
        {job?.status === "done" && (
          <>
            <Badge tone={job.found ? "emerald" : "amber"}>{job.found} question{job.found === 1 ? "" : "s"} found</Badge>
            {c && c.pending > 0 && <Link href={`/admin/knowledge/?source=${job.source_id}`} className="font-semibold text-indigo-700 hover:underline">{c.pending} to review</Link>}
            {c && c.approved > 0 && <span>{c.approved} added to the question bank</span>}
            {c && c.rejected > 0 && <span>{c.rejected} rejected</span>}
            {job.input_tokens !== null && <span className="text-slate-400">{job.input_tokens.toLocaleString()} in / {job.output_tokens?.toLocaleString()} out tokens</span>}
          </>
        )}
        {job?.status === "failed" && <Badge tone="rose">Couldn&apos;t read</Badge>}
        {job?.status === "failed" && job.error && <span className="text-rose-700">{job.error}</span>}
        {!reading(item) && (
          <Button variant="secondary" className="!px-3 !py-1.5" onClick={() => { setOpen(!open); setError(""); }} aria-expanded={open}>
            <BookPlus className="h-4 w-4" aria-hidden /> {job?.status === "done" ? "Read again" : "Add to knowledge base"}
          </Button>
        )}
      </div>

      {open && (
        <form noValidate onSubmit={start} className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-4">
          <p className="mb-2 text-sm font-semibold text-slate-900">Add “{item.title}” to the knowledge base</p>
          <p className="mb-3 text-xs text-slate-600">
            {item.kind === "question_paper" || item.kind === "worksheet"
              ? "Claude reads the pages, writes down every question with its answer, marks, difficulty and chapter, and notes how the paper is marked."
              : "Claude reads the pages and drafts new practice questions from them."}{" "}
            Nothing goes into the question bank until you approve it on the Knowledge base page.
            {together && " This is one page of a paper photographed in parts, so all its pages are read together."}
          </p>
          {ai && !ai.configured && (
            <Alert tone="warning" className="mb-3">
              <p>The Claude API key isn&apos;t set up. Add this line to <code>desktop/config.env</code> (with your own key), then restart OwlMate:</p>
              <pre className="mt-1 overflow-x-auto rounded bg-white/60 p-2 text-xs">OWLMATE_ANTHROPIC_KEY=your-key-here</pre>
            </Alert>
          )}
          {(!item.grade || !item.subject) && (
            <div className="grid gap-x-4 sm:grid-cols-2">
              {!item.grade && <SelectField name="grade" label="Grade" options={GRADES} required error={fields.grade} />}
              {!item.subject && <SelectField name="subject" label="Subject" options={SUBJECTS} required error={fields.subject} />}
            </div>
          )}
          <SelectField name="mode" label="What should it do?" placeholder="Choose automatically" error={fields.mode}
            options={[["extract", "Copy out the questions that are in it"], ["material", "Write new practice questions from it"]]}
            hint="Papers and worksheets are copied out; books and notes get new questions." />
          <SelectField name="board" label="Board" placeholder="CBSE (default)" error={fields.board}
            options={[["CBSE", "CBSE"], ["ICSE", "ICSE"], ["STATE", "State board"], ["OTHER", "Other"]]}
            hint="The questions are filed under this board, so only students of that board practise them." />
          {isPdf && !together && (
            <div className="grid gap-x-4 sm:grid-cols-2">
              <TextField name="page_from" label="From page" type="number" min={1} optional error={fields.page_from} />
              <TextField name="page_to" label="To page" type="number" min={1} optional hint={ai?.max_pages ? `At most ${ai.max_pages} pages at a time.` : undefined} />
            </div>
          )}
          <label className="mb-3 flex items-start gap-2 text-sm text-slate-800">
            <input type="checkbox" checked={confirm} onChange={(e) => setConfirm(e.target.checked)} className="mt-0.5 h-4 w-4 rounded border-slate-300" />
            <span>
              I understand the pages of this file will be <strong>sent to Anthropic&apos;s Claude</strong> over the internet to be read{item.from_parent ? ", and the parent who added it agreed to that" : ""}.
              {fields.send_to_ai && <span className="block text-xs font-medium text-rose-600">{fields.send_to_ai}</span>}
            </span>
          </label>
          {error && <Alert tone="error" className="mb-3">{error}</Alert>}
          <div className="flex gap-2">
            <Button type="submit" loading={busy} disabled={!confirm || (ai !== null && !ai.configured)}>Start reading</Button>
            <Button type="button" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
          </div>
        </form>
      )}
    </div>
  );
}
