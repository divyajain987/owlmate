"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { longDate } from "@/lib/format";
import type { AccessRequest, AccessStatus } from "@/lib/types";
import { Alert, Badge, Button, Card, EmptyState, Loading, PageHeader } from "@/components/ui";

const TONE: Record<AccessStatus, "amber" | "emerald" | "rose" | "slate"> = {
  requested: "amber", approved: "emerald", denied: "rose", revoked: "rose", withdrawn: "slate",
};
const LABEL: Record<AccessStatus, string> = {
  requested: "Waiting for you", approved: "Approved", denied: "Not approved", revoked: "Stopped by you", withdrawn: "Consent withdrawn",
};
const EVENT: Record<string, string> = {
  consented: "Agreed to the wording", reconsented: "Agreed to new wording", approved: "You approved", denied: "You did not approve",
  revoked: "You stopped sharing", withdrawn: "Parent withdrew consent",
};

export default function SharingPage() {
  const [items, setItems] = useState<AccessRequest[] | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const load = useCallback(() => api.get<AccessRequest[]>("/admin/library/access").then(setItems).catch((e) => setError(e.message)), []);
  useEffect(() => { load(); }, [load]);

  if (!items) return error ? <Alert tone="error">{error}</Alert> : <Loading />;

  return (
    <>
      <PageHeader
        title="Library access for parents"
        description="A parent has to read and agree to how what they add may be used before they can ask. You decide who may add to the content library. Their answer and the exact wording are saved here."
      />
      {notice && <Alert tone="success" className="mb-4">{notice}</Alert>}
      {error && <Alert tone="error" className="mb-4">{error}</Alert>}
      {items.length === 0 ? (
        <EmptyState title="No requests yet">When a parent asks to add to the content library, they show up here.</EmptyState>
      ) : (
        <ul className="space-y-3">
          {items.map((r) => (
            <RequestCard key={r.parent_id} r={r} onDone={async (m) => { setNotice(m); setError(""); await load(); }} onError={setError} />
          ))}
        </ul>
      )}
    </>
  );
}

function RequestCard({ r, onDone, onError }: { r: AccessRequest; onDone: (m: string) => void; onError: (m: string) => void }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);

  async function decide(action: "approve" | "deny" | "revoke") {
    setBusy(true);
    try {
      await api.post(`/admin/library/access/${r.parent_id}`, { action, note });
      setNote("");
      onDone(`${r.name}: ${action === "approve" ? "approved" : action === "deny" ? "not approved" : "sharing stopped"}.`);
    } catch (e) {
      onError(e instanceof Error ? e.message : "Couldn't do that.");
    } finally {
      setBusy(false);
    }
  }

  const canApprove = ["requested", "denied", "revoked"].includes(r.status);
  return (
    <li>
      <Card>
        <div className="flex flex-wrap items-center gap-2">
          <p className="font-semibold text-slate-900">{r.name}</p>
          <Badge tone={TONE[r.status]}>{LABEL[r.status]}</Badge>
          {!r.consent_current && r.status !== "withdrawn" && <Badge tone="amber">Agreed to older wording</Badge>}
          <span className="ml-auto text-xs text-slate-500">{r.children} child{r.children === 1 ? "" : "ren"} · {r.uploads} added</span>
        </div>
        <p className="mt-0.5 text-sm text-slate-600">{r.email}</p>
        <p className="mt-2 text-xs text-slate-600">Agreed {longDate(r.consented_at)} to version {r.consent_version}{r.decided_at ? ` · decided ${longDate(r.decided_at)}` : ""}{r.owner_note ? ` · your note: “${r.owner_note}”` : ""}</p>

        {r.status !== "withdrawn" && (
          <div className="mt-3">
            <label htmlFor={`note-${r.parent_id}`} className="block text-sm font-medium text-slate-800">Note (the parent can see it)</label>
            <input id={`note-${r.parent_id}`} value={note} onChange={(e) => setNote(e.target.value)} maxLength={500}
              className="mt-1 block w-full max-w-md rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30" />
            <div className="mt-2 flex flex-wrap gap-2">
              {canApprove && <Button onClick={() => decide("approve")} loading={busy}>Approve</Button>}
              {r.status === "requested" && <Button variant="secondary" onClick={() => decide("deny")} disabled={busy}>Don&apos;t approve</Button>}
              {r.status === "approved" && <Button variant="danger" onClick={() => decide("revoke")} loading={busy}>Stop sharing</Button>}
            </div>
          </div>
        )}
        {r.status === "withdrawn" && <p className="mt-3 text-sm text-slate-600">This parent took their consent back, so there is nothing to decide.</p>}

        <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="mt-3 text-sm font-medium text-indigo-700 hover:underline">
          {open ? "Hide what they agreed to and the history" : "Show what they agreed to and the history"}
        </button>
        {open && (
          <div className="mt-2 space-y-3">
            <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-3 text-xs text-slate-700">{r.consent_text}</pre>
            <ul className="space-y-1 text-xs text-slate-600">
              {r.history.map((h, i) => (
                <li key={i}>{longDate(h.at)} · {EVENT[h.event] ?? h.event}{h.consent_version ? ` (version ${h.consent_version})` : ""}{h.note ? ` · “${h.note}”` : ""}</li>
              ))}
            </ul>
          </div>
        )}
      </Card>
    </li>
  );
}
