"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { AdminSummary } from "@/lib/types";
import { Backups } from "@/components/backups";
import { Alert, Badge, Button, Card, LinkButton, Loading, PageHeader, SectionTitle } from "@/components/ui";

export default function AdminHome() {
  const { me } = useAuth();
  const [s, setS] = useState<AdminSummary | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const load = () => api.get<AdminSummary>("/admin/summary").then(setS).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  async function markAll() {
    setBusy(true);
    setError("");
    try {
      const r = await api.post<{ approved: number }>("/admin/review/approve-all");
      setNotice(`${r.approved} question${r.approved === 1 ? "" : "s"} marked as reviewed (in bulk). Children can now practise them.`);
      setAsking(false);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't do that.");
    } finally {
      setBusy(false);
    }
  }
  if (error) return <Alert tone="error">{error}</Alert>;
  if (!s || me?.role !== "admin") return <Loading />;

  return (
    <>
      <PageHeader
        title={`Welcome, ${me.profile.name}`}
        description="This area is only for the app owner. Parents and children can't open it. It locks after 20 minutes without use."
      />
      {notice && <Alert tone="success" className="mb-4">{notice}</Alert>}
      <div className="grid gap-4 md:grid-cols-2">
        <Card className="flex flex-col gap-3">
          <h2 className="font-semibold text-slate-900">Question review</h2>
          <p className="text-sm text-slate-600">Drafted questions stay hidden from children until you approve them.</p>
          <p className="flex flex-wrap gap-2">
            <Badge tone={s.review.pending ? "amber" : "emerald"}>{s.review.pending} to review</Badge>
            <Badge tone="emerald">{s.review.approved} approved</Badge>
            {s.review.rejected > 0 && <Badge tone="rose">{s.review.rejected} rejected</Badge>}
            <Badge>{s.review.drafts} drafts in all</Badge>
            {s.review.approved_in_bulk > 0 && <Badge tone="amber">{s.review.approved_in_bulk} approved in bulk, not read</Badge>}
          </p>
          {asking ? (
            <Alert tone="warning">
              <p>This makes all <strong>{s.review.pending}</strong> remaining questions visible to children <strong>without you reading them</strong>.
                They are marked as bulk approvals, so you can find and re-read them later. Rejected questions stay hidden.</p>
              <div className="mt-3 flex gap-2">
                <Button onClick={markAll} loading={busy}>Yes, mark all as reviewed</Button>
                <Button variant="secondary" onClick={() => setAsking(false)} disabled={busy}>Cancel</Button>
              </div>
            </Alert>
          ) : null}
          <div className="mt-auto flex flex-wrap gap-2">
            <LinkButton href="/admin/review/">Review questions</LinkButton>
            {s.review.pending > 0 && !asking && (
              <Button variant="secondary" onClick={() => setAsking(true)}>Mark all as reviewed</Button>
            )}
          </div>
        </Card>

        <Card className="flex flex-col gap-3">
          <h2 className="font-semibold text-slate-900">Student reports</h2>
          <p className="text-sm text-slate-600">Students can say a question looks wrong or isn't in their syllabus.</p>
          <p className="flex flex-wrap gap-2">
            <Badge tone={s.reports.open ? "amber" : "emerald"}>{s.reports.open} to look at</Badge>
          </p>
          <div className="mt-auto"><LinkButton href="/admin/reports/">Read the reports</LinkButton></div>
        </Card>

        <Card className="flex flex-col gap-3">
          <h2 className="font-semibold text-slate-900">Feedback about the app</h2>
          <p className="text-sm text-slate-600">Ideas, problems and questions sent by parents and children. You can reply, and they see it.</p>
          <p className="flex flex-wrap gap-2">
            <Badge tone={s.feedback.new ? "amber" : "emerald"}>{s.feedback.new} new</Badge>
          </p>
          <div className="mt-auto"><LinkButton href="/admin/feedback/">Read the feedback</LinkButton></div>
        </Card>

        <Card className="flex flex-col gap-3">
          <h2 className="font-semibold text-slate-900">Content library</h2>
          <p className="text-sm text-slate-600">Books, question papers, worksheets and links used to improve the questions.</p>
          <p className="flex flex-wrap gap-2">
            <Badge>{s.library.total} item{s.library.total === 1 ? "" : "s"}</Badge>
            {s.library.needs_ocr > 0 && <Badge tone="amber">{s.library.needs_ocr} scanned (need OCR)</Badge>}
            {s.library.access_requests > 0 && <Badge tone="amber">{s.library.access_requests} parent{s.library.access_requests === 1 ? "" : "s"} asking for access</Badge>}
          </p>
          <div className="mt-auto flex flex-wrap gap-2">
            <LinkButton href="/admin/library/">Open the library</LinkButton>
            <LinkButton href="/admin/sharing/" variant="secondary">Library access</LinkButton>
          </div>
        </Card>
      </div>
      <SectionTitle>Backups</SectionTitle>
      <Backups />
    </>
  );
}
