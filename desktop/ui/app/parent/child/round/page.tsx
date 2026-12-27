"use client";

import { useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import type { RoundResults } from "@/lib/types";
import { ResultsView } from "@/components/results-view";
import { Alert, Loading, PageHeader } from "@/components/ui";

export default function ChildRoundPage() {
  const params = useSearchParams();
  const id = Number(params.get("id"));
  const round = Number(params.get("round"));
  const [r, setR] = useState<RoundResults | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!id || !round) { setError("No round chosen."); return; }
    api.get<RoundResults>(`/parent/children/${id}/rounds/${round}`).then(setR).catch((e) => setError(e.message));
  }, [id, round]);

  if (error) return <Alert tone="error">{error}</Alert>;
  if (!r || !r.child) return <Loading />;
  return (
    <>
      <PageHeader title={`${r.child.first_name}'s round`} back={{ href: `/parent/child/?id=${id}`, label: `${r.child.first_name}'s progress` }} />
      <ResultsView r={r} whose={`${r.child.first_name}'s`} showCheer={false} />
    </>
  );
}
