"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { gradeLabel, pct, timeAgo } from "@/lib/format";
import type { ChildProgress, ChildSummary } from "@/lib/types";
import { ActivityStrip } from "@/components/charts";
import { Alert, Badge, Card, EmptyState, LinkButton, Loading, PageHeader } from "@/components/ui";

interface Row { child: ChildSummary; progress: ChildProgress | null }

export default function ParentHome() {
  const { me } = useAuth();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    (async () => {
      const children = await api.get<ChildSummary[]>("/parent/children");
      const progress = await Promise.all(
        children.map((c) => api.get<ChildProgress>(`/parent/children/${c.id}/progress`).catch(() => null)),
      );
      setRows(children.map((child, i) => ({ child, progress: progress[i] })));
    })().catch((e) => setError(e.message));
  }, []);

  if (error) return <Alert tone="error">{error}</Alert>;
  if (!rows || me?.role !== "parent") return <Loading />;

  return (
    <>
      <PageHeader
        title={`Hi ${me.profile.first_name}`}
        description="Your children and how they're doing. To keep their practice private, this area locks after 20 minutes without use."
        actions={<LinkButton href="/parent/add/">+ Add a child</LinkButton>}
      />
      {rows.length > 0 && (
        <div className="mb-5 flex flex-wrap gap-2" aria-label="Quick actions">
          <LinkButton href="/parent/study-plans/#tests">Make a practice test</LinkButton>
          <LinkButton href="/parent/content-library/" variant="secondary">Add a paper to the library</LinkButton>
          <LinkButton href="/parent/rewards/" variant="secondary">Stars and treats</LinkButton>
        </div>
      )}
      {rows.length === 0 ? (
        <EmptyState title="No children yet" action={<LinkButton href="/parent/add/">Add your first child</LinkButton>}>
          Add a child to give them a username and password. They can then log in and practise.
        </EmptyState>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {rows.map(({ child: c, progress: p }) => {
            const weak = p?.chapters.flatMap((ch) => ch.weak_sub_topics) ?? [];
            return (
              <Card key={c.id} className="flex flex-col gap-4">
                <div className="flex items-start gap-3">
                  <span aria-hidden className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-lg font-semibold text-white">
                    {c.first_name.slice(0, 1).toUpperCase()}
                  </span>
                  <div className="min-w-0">
                    <h2 className="truncate font-semibold text-slate-900">{c.first_name} {c.last_name}</h2>
                    <p className="truncate text-sm text-slate-500">{gradeLabel(c)} · {c.school}</p>
                  </div>
                  {!c.has_password && <Badge tone="rose">No login yet</Badge>}
                </div>

                <dl className="grid grid-cols-3 gap-2 text-sm">
                  <div><dt className="text-xs text-slate-500">Latest score</dt><dd className="font-semibold tabular-nums">{c.latest_round ? pct(c.latest_round.percent) : "–"}</dd></div>
                  <div><dt className="text-xs text-slate-500">Days practised</dt><dd className="font-semibold tabular-nums">{c.days_practised}</dd></div>
                  <div><dt className="text-xs text-slate-500">Last practised</dt><dd className="font-semibold">{timeAgo(c.last_practised)}</dd></div>
                </dl>

                {p ? <ActivityStrip activity={p.activity} /> : null}

                {weak.length > 0 ? (
                  <p className="text-sm text-slate-700">
                    <span className="font-medium">Needs practice:</span>{" "}
                    {weak.slice(0, 2).map((w) => w.sub_topic).join(", ")}{weak.length > 2 ? ` and ${weak.length - 2} more` : ""}
                  </p>
                ) : c.answers === 0 ? (
                  <p className="text-sm text-slate-500">Hasn&apos;t practised yet.</p>
                ) : c.latest_round ? null : (
                  <p className="text-sm text-slate-500">{c.answers} answer{c.answers === 1 ? "" : "s"} so far, round not finished yet.</p>
                )}

                <div className="mt-auto flex gap-2">
                  <LinkButton href={`/parent/child/?id=${c.id}`}>View progress</LinkButton>
                  {!c.has_password && <LinkButton href={`/parent/child/login/?id=${c.id}`} variant="secondary">Set up login</LinkButton>}
                </div>
              </Card>
            );
          })}
        </div>
      )}
      <p className="mt-6 text-sm text-slate-500">
        Your name and login email are under <Link href="/parent/account/" className="text-indigo-700 hover:underline">Account</Link>.
      </p>
    </>
  );
}
