"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { AdminFeedbackItem } from "@/lib/types";
import { Alert, Badge, Button, Card, EmptyState, Loading, PageHeader } from "@/components/ui";

type Tab = "new" | "seen" | "done" | "all";
const TABS: { id: Tab; label: string }[] = [{ id: "new", label: "New" }, { id: "seen", label: "Read" }, { id: "done", label: "Done" }, { id: "all", label: "All" }];
const KIND_TONE: Record<string, "slate" | "indigo" | "emerald" | "amber" | "rose"> = { problem: "rose", idea: "indigo", question: "amber", content: "slate", praise: "emerald" };

export default function AdminFeedbackPage() {
  const [tab, setTab] = useState<Tab>("new");
  const [data, setData] = useState<{ counts: Record<string, number>; items: AdminFeedbackItem[] } | null>(null);
  const [error, setError] = useState("");
  const load = useCallback(() => {
    api.get<{ counts: Record<string, number>; items: AdminFeedbackItem[] }>(`/admin/feedback?status=${tab}`).then(setData).catch((e) => setError(e.message));
  }, [tab]);
  useEffect(() => { setData(null); load(); }, [load]);

  async function patch(id: number, body: { status?: string; owner_note?: string }) {
    setError("");
    try { await api.patch(`/admin/feedback/${id}`, body); load(); } catch (e) { setError(e instanceof Error ? e.message : "Couldn't save that."); }
  }

  return (
    <>
      <PageHeader title="Feedback" description="Ideas, problems and questions from parents and children about the app. A reply you write here is shown to the person who sent it." />
      <div role="tablist" aria-label="Status" className="mb-4 flex gap-2">
        {TABS.map((t) => (
          <button key={t.id} role="tab" aria-selected={tab === t.id} onClick={() => setTab(t.id)}
            className={tab === t.id ? "rounded-lg bg-indigo-600 px-3 py-1.5 text-sm font-semibold text-white" : "rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold text-slate-800 hover:border-slate-300"}>
            {t.label}{t.id !== "all" && data ? ` (${data.counts[t.id] ?? 0})` : ""}
          </button>
        ))}
      </div>
      {error && <Alert tone="error" className="mb-4">{error}</Alert>}
      {!data ? <Loading /> : data.items.length === 0 ? <EmptyState title="Nothing here">No feedback in this list.</EmptyState> : (
        <ul className="space-y-3">
          {data.items.map((f) => <Item key={f.id} f={f} onPatch={patch} />)}
        </ul>
      )}
    </>
  );
}

function Item({ f, onPatch }: { f: AdminFeedbackItem; onPatch: (id: number, b: { status?: string; owner_note?: string }) => void }) {
  const [reply, setReply] = useState(f.reply ?? "");
  const who = f.child ? `${f.child.name} (Grade ${f.child.grade}${f.child.school ? `, ${f.child.school}` : ""}, ${f.child.board}), a child of ${f.parent_name ?? "a parent"}` : `${f.parent_name ?? "A parent"}`;
  return (
    <li>
      <Card>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={KIND_TONE[f.kind]}>{f.kind_name}</Badge>
          <Badge tone={f.status === "new" ? "amber" : f.status === "done" ? "emerald" : "indigo"}>{f.status === "seen" ? "read" : f.status}</Badge>
          <span className="text-xs text-slate-500">{new Date(f.created_at).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</span>
        </div>
        <p className="mt-1 text-xs text-slate-600">From {who}{f.parent_email ? ` · ${f.parent_email}` : ""}{f.page ? ` · from ${f.page}` : ""}</p>
        {f.device && <p className="truncate text-xs text-slate-400" title={f.device}>{f.device}</p>}
        <p className="mt-2 whitespace-pre-wrap text-sm text-slate-900">{f.text}</p>
        <label htmlFor={`reply-${f.id}`} className="mt-3 block text-xs font-medium text-slate-600">Your reply (they will see it)</label>
        <textarea id={`reply-${f.id}`} rows={2} maxLength={1000} value={reply} onChange={(e) => setReply(e.target.value)}
          className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
        <div className="mt-2 flex flex-wrap gap-2">
          <Button onClick={() => onPatch(f.id, { owner_note: reply })} disabled={reply.trim() === (f.reply ?? "")}>Save reply</Button>
          {f.status !== "seen" && <Button variant="secondary" onClick={() => onPatch(f.id, { status: "seen" })}>Mark as read</Button>}
          {f.status !== "done" && <Button variant="secondary" onClick={() => onPatch(f.id, { status: "done" })}>Mark as done</Button>}
          {f.status === "done" && <Button variant="ghost" onClick={() => onPatch(f.id, { status: "new" })}>Reopen</Button>}
        </div>
      </Card>
    </li>
  );
}
