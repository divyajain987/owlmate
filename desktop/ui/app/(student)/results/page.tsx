"use client";

import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import type { RoundResults, RoundStart } from "@/lib/types";
import { ResultsView } from "@/components/results-view";
import { Alert, Button, LinkButton, Loading } from "@/components/ui";

export default function ResultsPage() {
  const roundId = Number(useSearchParams().get("round"));
  const router = useRouter();
  const [r, setR] = useState<RoundResults | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<"retry" | "again" | null>(null);

  useEffect(() => {
    if (!roundId) { router.replace("/practice/"); return; }
    api.get<RoundResults>(`/rounds/${roundId}`).then(setR).catch((e) => setError(e.message));
  }, [roundId, router]);

  async function startRound(kind: "retry" | "again") {
    if (!r) return;
    setBusy(kind);
    try {
      const again = r.chapter.chapters
        ? { chapter_keys: r.chapter.chapters, difficulty: r.chapter.difficulty, count: r.chapter.count }
        : { chapter_key: r.chapter.key };
      const body = kind === "retry" ? { kind: "retry_wrong", from_round_id: r.round_id } : again;
      const round = await api.post<RoundStart>("/rounds", body);
      router.push(`/practice/play/?round=${round.round_id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't start.");
      setBusy(null);
    }
  }

  if (error && !r) return <Alert tone="error">{error}</Alert>;
  if (!r) return <Loading />;

  return (
    <>
      {error && <Alert tone="error" className="mb-4">{error}</Alert>}
      <ResultsView
        r={r} whose="Your" showCheer markable
        actions={
          <>
            {r.to_retry > 0 && <Button onClick={() => startRound("retry")} loading={busy === "retry"}>Retry wrong ({r.to_retry})</Button>}
            <Button variant="secondary" onClick={() => startRound("again")} loading={busy === "again"}>{r.chapter.chapters ? "Practise these again" : "Practise whole chapter"}</Button>
            <LinkButton href="/practice/" variant="secondary">Choose other topics</LinkButton>
          </>
        }
      />
    </>
  );
}
