"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { pct } from "@/lib/format";
import type { Chapter, Progress, RoundStart } from "@/lib/types";
import { Alert, Badge, Button, Card, EmptyState, Loading, PageHeader, SectionTitle } from "@/components/ui";

export default function PracticePage() {
  const { me } = useAuth();
  const router = useRouter();
  const [data, setData] = useState<{ chapters: Chapter[]; progress: Progress } | null>(null);
  const [starting, setStarting] = useState<string | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api.get<Chapter[]>("/chapters"), api.get<Progress>("/progress")])
      .then(([chapters, progress]) => setData({ chapters, progress }))
      .catch((e) => setError(e.message));
  }, []);

  async function start(c: Chapter) {
    setStarting(c.key);
    setError("");
    try {
      const round = await api.post<RoundStart>("/rounds", { chapter_key: c.key });
      router.push(`/practice/play/?round=${round.round_id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't start.");
      setStarting(null);
    }
  }

  if (error && !data) return <Alert tone="error">{error}</Alert>;
  if (!data || me?.role !== "child") return <Loading />;

  const byKey = Object.fromEntries(data.progress.chapters.map((c) => [c.key, c]));
  const groups = new Map<string, Chapter[]>();
  for (const c of data.chapters) groups.set(c.subject_name, [...(groups.get(c.subject_name) ?? []), c]);

  return (
    <>
      <PageHeader
        title={`Hi ${me.profile.first_name}! What shall we practise today?`}
        description="Pick a chapter. You'll see straight away whether each answer is right."
      />
      {error && <Alert tone="error" className="mb-4">{error}</Alert>}
      {data.chapters.length === 0 && (
        <EmptyState title={`No Grade ${me.profile.grade} chapters yet`}>
          Chapters appear here when question files for your grade are added to the data folder.
        </EmptyState>
      )}
      {[...groups.entries()].map(([subject, list]) => (
        <section key={subject}>
          <SectionTitle>{subject}</SectionTitle>
          <div className="grid gap-3 sm:grid-cols-2">
            {list.map((c) => {
              const p = byKey[c.key];
              return (
                <Card key={c.key} className="flex flex-col justify-between gap-4">
                  <div>
                    <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Chapter {c.chapter_no}</p>
                    <h3 className="mt-0.5 font-semibold text-slate-900">{c.title}</h3>
                    <p className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-600">
                      <span>{c.practice_count} questions</span>
                      {c.later_count > 0 && <Badge tone="amber">{c.later_count} written coming later</Badge>}
                      {p?.rounds ? <Badge tone="emerald">Best {pct(p.best_percent)}</Badge> : null}
                    </p>
                  </div>
                  {c.practice_count > 0 ? (
                    <Button onClick={() => start(c)} loading={starting === c.key} variant={p?.rounds ? "secondary" : "primary"}>
                      {p?.rounds ? "Practise again" : "Start"}
                    </Button>
                  ) : (
                    <p className="text-sm text-slate-500">Not ready yet</p>
                  )}
                </Card>
              );
            })}
          </div>
        </section>
      ))}
    </>
  );
}
