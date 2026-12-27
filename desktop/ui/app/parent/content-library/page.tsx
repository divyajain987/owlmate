"use client";

import { useCallback, useEffect, useState } from "react";
import { Camera, FileText, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { dayLabel } from "@/lib/format";
import type { Child, LibraryAccess, Source } from "@/lib/types";
import { PaperUploadForm } from "@/components/paper-upload";
import { Alert, Badge, Button, Card, EmptyState, Loading, PageHeader, SectionTitle } from "@/components/ui";

export default function SharePapersPage() {
  const [access, setAccess] = useState<LibraryAccess | null>(null);
  const [uploads, setUploads] = useState<Source[]>([]);
  const [children, setChildren] = useState<Child[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    try {
      const [a, u] = await Promise.all([api.get<LibraryAccess>("/parent/library/access"), api.get<Source[]>("/parent/library/uploads")]);
      setAccess(a);
      setUploads(u);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't load this page.");
    }
  }, []);
  useEffect(() => { load(); api.get<Child[]>("/parent/children").then(setChildren).catch(() => undefined); }, [load]);

  if (error && !access) return <Alert tone="error">{error}</Alert>;
  if (!access) return <Loading />;

  const needsAgreement = access.can_request;
  const grades = [...new Set(children.map((c) => c.grade))].sort((a, b) => a - b);

  return (
    <>
      <PageHeader
        title="Content library"
        description="Add papers, worksheets, books and notes to help OwlMate grow its question bank. This is optional and needs your agreement first."
      />
      {notice && <Alert tone="success" className="mb-4">{notice}</Alert>}
      {error && <Alert tone="error" className="mb-4">{error}</Alert>}

      {needsAgreement ? (
        <ConsentCard access={access} onDone={async (m) => { setNotice(m); await load(); }} onError={setError} />
      ) : access.status === "requested" ? (
        <Card>
          <Badge tone="amber">Waiting for the app owner</Badge>
          <p className="mt-3 text-sm text-slate-700">
            You agreed on {dayLabel((access.consented_at ?? "").slice(0, 10))}. The app owner decides who can add to the library, and
            you can start as soon as they approve you.
          </p>
          <WithdrawButton onDone={async () => { setNotice("Your consent is withdrawn. Nothing more will be added."); await load(); }} onError={setError} />
        </Card>
      ) : access.status === "approved" ? (
        <>
          <Card>
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <Badge tone="emerald">Approved</Badge>
              <span className="text-xs text-slate-500">You agreed on {dayLabel((access.consented_at ?? "").slice(0, 10))}</span>
            </div>
            <h2 className="mb-1 font-semibold text-slate-900">Add to the library</h2>
            <p className="mb-4 text-xs text-slate-500">Upload files (a PDF book, a worksheet, a paper), several at once or as a zip, or take pictures of each page. Only the app owner can see them.</p>
            <PaperUploadForm
              endpoint="/parent/library/uploads"
              zipEndpoint="/parent/library/zip"
              kinds={access.kinds.map((k) => [k.value, k.label])}
              defaultKind="question_paper"
              grades={grades.length ? grades.map((g) => [String(g), `Grade ${g}`]) : undefined}
              requireClass
              onUploaded={async (items) => { setNotice(`${items.length} file${items.length === 1 ? "" : "s"} added. Thank you!`); await load(); }}
            />
          </Card>

          <SectionTitle hint={`${uploads.length} added`}>What you have added</SectionTitle>
          {uploads.length === 0 ? (
            <EmptyState title="Nothing added yet">Papers, worksheets, books and notes you add show up here.</EmptyState>
          ) : (
            <ul className="space-y-2">
              {uploads.map((u) => <UploadRow key={u.id} u={u} onRemoved={async () => { setNotice("Removed."); await load(); }} onError={setError} />)}
            </ul>
          )}
          <div className="mt-8"><WithdrawButton onDone={async () => { setNotice("Your consent is withdrawn. No more can be added."); await load(); }} onError={setError} /></div>
        </>
      ) : (
        <Card>
          <Badge tone="rose">{access.status === "denied" ? "Not approved" : "Access stopped"}</Badge>
          <p className="mt-3 text-sm text-slate-700">
            {access.status === "denied" ? "The app owner hasn't approved adding to the library for your account." : "The app owner has stopped adding to the library for your account."}
            {access.owner_note && <> They said: “{access.owner_note}”.</>} If you have questions, please ask them.
          </p>
        </Card>
      )}
    </>
  );
}

function ConsentCard({ access, onDone, onError }: { access: LibraryAccess; onDone: (message: string) => void; onError: (m: string) => void }) {
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const c = access.consent;
  const again = access.status === "approved" || access.status === "requested";

  async function send() {
    setBusy(true);
    onError("");
    try {
      await api.post("/parent/library/access", { agreed: [...ticked] });
      onDone(again ? "Thank you. Your agreement is up to date." : "Thank you. The app owner will look at your request.");
    } catch (e) {
      onError(e instanceof Error ? e.message : "Couldn't send that.");
      setBusy(false);
    }
  }

  return (
    <Card>
      {again && <Alert tone="info" className="mb-4">The wording below has changed since you agreed. Please read it and agree again to keep adding to the library.</Alert>}
      {access.status === "withdrawn" && <Alert tone="info" className="mb-4">You withdrew your consent earlier. You can agree again below.</Alert>}
      <h2 className="text-lg font-semibold text-slate-900">{c.title}</h2>
      <div className="mt-3 space-y-2 text-sm text-slate-700">{c.paragraphs.map((p) => <p key={p}>{p}</p>)}</div>
      <fieldset className="mt-5 space-y-3">
        <legend className="text-sm font-medium text-slate-900">To go ahead, tick both boxes</legend>
        {c.checks.map((k) => (
          <label key={k.id} className="flex items-start gap-2 text-sm text-slate-800">
            <input type="checkbox" className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600" checked={ticked.has(k.id)}
              onChange={() => setTicked((t) => { const n = new Set(t); if (n.has(k.id)) n.delete(k.id); else n.add(k.id); return n; })} />
            <span>{k.text}</span>
          </label>
        ))}
      </fieldset>
      <p className="mt-3 text-xs text-slate-500">Your answer and these exact words are saved, with the date, so the app owner can see what you agreed to. Version {c.version}.</p>
      <Button className="mt-4" onClick={send} loading={busy} disabled={ticked.size < c.checks.length}>
        {again ? "I agree" : "I agree, and ask for access"}
      </Button>
    </Card>
  );
}

function WithdrawButton({ onDone, onError }: { onDone: () => void; onError: (m: string) => void }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  async function go() {
    setBusy(true);
    try { await api.delete("/parent/library/access"); onDone(); } catch (e) { onError(e instanceof Error ? e.message : "Couldn't do that."); setBusy(false); }
  }
  return asking ? (
    <Alert tone="warning" className="mt-4">
      <p>Withdraw your consent? You won&apos;t be able to add anything more until you agree again. Things you already added, and any questions made from them, stay in OwlMate&apos;s library and question bank, and you can&apos;t remove them afterwards.</p>
      <div className="mt-2 flex gap-2">
        <Button variant="danger" onClick={go} loading={busy}>Yes, withdraw</Button>
        <Button variant="secondary" onClick={() => setAsking(false)} disabled={busy}>Keep adding</Button>
      </div>
    </Alert>
  ) : (
    <Button variant="ghost" className="mt-4 !text-rose-700" onClick={() => setAsking(true)}>Withdraw my consent</Button>
  );
}

function UploadRow({ u, onRemoved, onError }: { u: Source; onRemoved: () => void; onError: (m: string) => void }) {
  const [asking, setAsking] = useState(false);
  async function remove() {
    try { await api.delete(`/parent/library/uploads/${u.id}`); onRemoved(); } catch (e) { onError(e instanceof Error ? e.message : "Couldn't remove that."); }
  }
  return (
    <li>
      <Card className="flex flex-wrap items-center justify-between gap-3 !p-3">
        <div className="min-w-0">
          <p className="flex items-center gap-2 font-medium text-slate-900">
            {u.via === "camera" ? <Camera className="h-4 w-4 text-slate-500" aria-label="Taken with the camera" /> : <FileText className="h-4 w-4 text-slate-500" aria-hidden />}
            <span className="truncate">{u.title}</span>
          </p>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-600">
            <Badge tone="indigo">{u.kind_name}</Badge>
            {u.subject_name && <span>{u.subject_name}</span>}
            {u.grade && <span>Grade {u.grade}</span>}
            {u.exam_year && <span>{u.exam_year}</span>}
            {u.exam_name && <span>{u.exam_name}</span>}
            {u.total_marks && <span>{u.total_marks} marks</span>}
            <span>{u.status === "needs_ocr" ? "Received (a picture, to be read later)" : "Received"}</span>
          </p>
        </div>
        {asking ? (
          <span className="flex gap-2">
            <Button variant="danger" onClick={remove}>Yes, remove</Button>
            <Button variant="ghost" onClick={() => setAsking(false)}>Keep</Button>
          </span>
        ) : (
          <Button variant="ghost" className="!text-rose-700" onClick={() => setAsking(true)}><Trash2 className="h-4 w-4" aria-hidden /> Remove</Button>
        )}
      </Card>
    </li>
  );
}
