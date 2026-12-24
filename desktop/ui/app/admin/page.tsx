"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { AdminSummary } from "@/lib/types";
import { Alert, Badge, Card, LinkButton, Loading, PageHeader } from "@/components/ui";

export default function AdminHome() {
  const { me } = useAuth();
  const [s, setS] = useState<AdminSummary | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { api.get<AdminSummary>("/admin/summary").then(setS).catch((e) => setError(e.message)); }, []);
  if (error) return <Alert tone="error">{error}</Alert>;
  if (!s || me?.role !== "admin") return <Loading />;

  return (
    <>
      <PageHeader
        title={`Welcome, ${me.profile.name}`}
        description="This area is only for the app owner. Parents and children can't open it. It locks after 20 minutes without use."
      />
      <div className="grid gap-4 md:grid-cols-2">
        <Card className="flex flex-col gap-3">
          <h2 className="font-semibold text-slate-900">Question review</h2>
          <p className="text-sm text-slate-600">Drafted questions stay hidden from children until you approve them.</p>
          <p className="flex flex-wrap gap-2">
            <Badge tone={s.review.pending ? "amber" : "emerald"}>{s.review.pending} to review</Badge>
            <Badge tone="emerald">{s.review.approved} approved</Badge>
            {s.review.rejected > 0 && <Badge tone="rose">{s.review.rejected} rejected</Badge>}
            <Badge>{s.review.drafts} drafts in all</Badge>
          </p>
          <div className="mt-auto"><LinkButton href="/admin/review/">Review questions</LinkButton></div>
        </Card>

        <Card className="flex flex-col gap-3">
          <h2 className="font-semibold text-slate-900">Content library</h2>
          <p className="text-sm text-slate-600">Books, question papers, worksheets and links used to improve the questions.</p>
          <p className="flex flex-wrap gap-2">
            <Badge>{s.library.total} item{s.library.total === 1 ? "" : "s"}</Badge>
            {s.library.needs_ocr > 0 && <Badge tone="amber">{s.library.needs_ocr} scanned (need OCR)</Badge>}
          </p>
          <div className="mt-auto"><LinkButton href="/admin/library/">Open the library</LinkButton></div>
        </Card>
      </div>
      <p className="mt-6 text-sm text-slate-500">
        Backups and family accounts are managed from a parent login under{" "}
        <Link href="/login/?tab=parent" className="text-indigo-700 hover:underline">Account</Link>.
      </p>
    </>
  );
}
