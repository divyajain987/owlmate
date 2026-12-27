"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { RewardSummary } from "@/lib/types";
import { Alert, Loading, PageHeader } from "@/components/ui";
import { RewardsView } from "@/components/rewards-view";

export default function RewardsPage() {
  const [data, setData] = useState<RewardSummary | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try { setData(await api.get<RewardSummary>("/rewards")); } catch (e) { setError(e instanceof Error ? e.message : "Couldn't load your rewards."); }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function act(run: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try { await run(); await load(); } catch (e) { setError(e instanceof Error ? e.message : "That didn't work."); } finally { setBusy(false); }
  }

  if (!data) return error ? <Alert tone="error">{error}</Alert> : <Loading />;
  return (
    <>
      <PageHeader title="Rewards" description="Stars for practising, badges to collect, and treats from your parent." />
      {error && <Alert tone="error" className="mb-4">{error}</Alert>}
      <RewardsView
        data={data}
        who="You"
        busy={busy}
        onAsk={(id) => act(() => api.post(`/rewards/treats/${id}/ask`))}
        onCancel={(id) => act(() => api.delete(`/rewards/claims/${id}`))}
      />
    </>
  );
}
