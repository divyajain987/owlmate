"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import type { ReviewOverview } from "@/lib/types";
import { Alert, Badge, Card, EmptyState, Loading, PageHeader } from "@/components/ui";

export default function ReviewPage() {
  const [data, setData] = useState<ReviewOverview | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { api.get<ReviewOverview>("/admin/review").then(setData).catch((e) => setError(e.message)); }, []);
  if (error) return <Alert tone="error">{error}</Alert>;
  if (!data) return <Loading />;

  const bySubject = new Map<string, typeof data.chapters>();
  for (const c of data.chapters) bySubject.set(c.subject_name, [...(bySubject.get(c.subject_name) ?? []), c]);

  return (
    <>
      <PageHeader
        title="Review questions"
        description="New questions are drafts. Children can't see a question until you approve it. Check the answer and the explanation, then approve or reject."
      />
      {data.chapters.length === 0 ? (
        <EmptyState title="Nothing to review">Drafted questions appear here when they are added to the question bank.</EmptyState>
      ) : (
        <>
          <Alert tone={data.pending_total ? "warning" : "success"} className="mb-6">
            {data.pending_total
              ? <>{data.pending_total} question{data.pending_total === 1 ? "" : "s"} waiting for review.</>
              : "Everything has been reviewed."}
            {data.approved_in_bulk_total > 0 && <> {data.approved_in_bulk_total} {data.approved_in_bulk_total === 1 ? "was" : "were"} approved in bulk without being read.</>}
          </Alert>
          {[...bySubject.entries()].map(([subject, list]) => (
            <section key={subject} className="mb-6">
              <h2 className="mb-2 text-lg font-semibold text-slate-900">{subject}</h2>
              <div className="grid gap-3 sm:grid-cols-2">
                {list.map((c) => (
                  <Card key={c.key} className="flex flex-col justify-between gap-3">
                    <div>
                      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Chapter {c.chapter_no}</p>
                      <h3 className="font-semibold text-slate-900">{c.title}</h3>
                      <p className="mt-2 flex flex-wrap gap-2 text-xs">
                        <Badge tone={c.pending ? "amber" : "slate"}>{c.pending} to review</Badge>
                        <Badge tone="emerald">{c.approved} approved</Badge>
                        {c.rejected > 0 && <Badge tone="rose">{c.rejected} rejected</Badge>}
                        {c.approved_in_bulk > 0 && <Badge tone="amber">{c.approved_in_bulk} in bulk, not read</Badge>}
                      </p>
                    </div>
                    <Link
                      href={`/admin/review/chapter/?key=${encodeURIComponent(c.key)}`}
                      className="text-sm font-medium text-indigo-700 hover:underline"
                    >
                      {c.pending ? "Review these →" : "Look again →"}
                    </Link>
                  </Card>
                ))}
              </div>
            </section>
          ))}
        </>
      )}
    </>
  );
}
