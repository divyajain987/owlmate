"use client";

import { useCallback, useEffect, useState } from "react";
import { Star, Trash2 } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { ParentRewards, RewardSummary } from "@/lib/types";
import { Alert, Badge, Button, Card, Loading, PageHeader, SectionTitle, SelectField, TextField } from "@/components/ui";
import { RewardsView } from "@/components/rewards-view";

export default function ParentRewardsPage() {
  const [data, setData] = useState<ParentRewards | null>(null);
  const [childId, setChildId] = useState<number | null>(null);
  const [detail, setDetail] = useState<RewardSummary | null>(null);
  const [error, setError] = useState("");
  const [fields, setFields] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const d = await api.get<ParentRewards>("/parent/rewards");
      setData(d);
      setChildId((c) => c ?? d.children[0]?.id ?? null);
    } catch (e) { setError(e instanceof Error ? e.message : "Couldn't load rewards."); }
  }, []);
  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (childId) api.get<RewardSummary>(`/parent/children/${childId}/rewards`).then(setDetail).catch((e) => setError(e.message));
  }, [childId, data]);

  async function act(run: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    setFields({});
    try { await run(); await load(); } catch (e) {
      if (e instanceof ApiError) { setError(e.message); setFields(e.fields); } else setError("That didn't work.");
    } finally { setBusy(false); }
  }

  async function addTreat(ev: React.FormEvent<HTMLFormElement>) {
    ev.preventDefault();
    const form = ev.currentTarget;
    const f = new FormData(form);
    await act(async () => {
      await api.post("/parent/rewards/treats", {
        title: String(f.get("title") || "").trim(), cost: Number(f.get("cost") || 0),
        student_id: f.get("student_id") ? Number(f.get("student_id")) : null,
      });
      form.reset();
    });
  }

  if (!data) return error ? <Alert tone="error">{error}</Alert> : <Loading />;
  if (data.children.length === 0) {
    return (
      <>
        <PageHeader title="Rewards" />
        <Alert tone="info">Add a child first. Then you can set treats for them to work towards.</Alert>
      </>
    );
  }
  const waiting = data.requests.filter((r) => r.status === "requested");
  const child = data.children.find((c) => c.id === childId);

  return (
    <>
      <PageHeader title="Rewards" description="Children earn stars for practising honestly. You set the treats, and you give them." />
      {error && <Alert tone="error" className="mb-4">{error}</Alert>}

      {waiting.length > 0 && (
        <>
          <SectionTitle hint="Give the treat in real life, then press Given. Their stars are spent then.">Asking for a treat</SectionTitle>
          <ul className="space-y-2">
            {waiting.map((r) => (
              <li key={r.id}>
                <Card className="flex flex-wrap items-center justify-between gap-3 border-amber-300 bg-amber-50/50">
                  <p className="text-slate-900"><strong>{r.child}</strong> would like <strong>{r.title}</strong> <span className="text-sm text-slate-600">({r.cost} stars)</span></p>
                  <div className="flex gap-2">
                    <Button disabled={busy} onClick={() => act(() => api.post(`/parent/rewards/claims/${r.id}`, { decision: "given" }))}>Given</Button>
                    <Button variant="secondary" disabled={busy} onClick={() => act(() => api.post(`/parent/rewards/claims/${r.id}`, { decision: "declined", note: "Not today" }))}>Not today</Button>
                  </div>
                </Card>
              </li>
            ))}
          </ul>
        </>
      )}

      <SectionTitle hint="Anything that is a treat in your family: a trip, a film night, extra game time">Treats you have set</SectionTitle>
      <Card>
        <form noValidate onSubmit={addTreat} className="grid gap-x-4 sm:grid-cols-4">
          <div className="sm:col-span-2"><TextField name="title" label="Treat" placeholder="Ice cream trip" maxLength={80} error={fields.title} required /></div>
          <TextField name="cost" label="Stars" type="number" min={1} max={10000} error={fields.cost} required />
          <SelectField name="student_id" label="For" placeholder="All my children" options={data.children.map((c) => [String(c.id), c.first_name])} />
          <div className="sm:col-span-4"><Button type="submit" loading={busy}>Add treat</Button></div>
        </form>
        {data.treats.length > 0 && (
          <ul className="mt-4 divide-y divide-slate-100 text-sm">
            {data.treats.map((t) => (
              <li key={t.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span className={t.active ? "text-slate-900" : "text-slate-400 line-through"}>
                  {t.title} <span className="inline-flex items-center gap-0.5 text-amber-700"><Star className="h-3.5 w-3.5" aria-hidden />{t.cost}</span>
                  <span className="ml-2 text-xs text-slate-500">for {t.for ?? "all"}</span>
                </span>
                <span className="flex gap-1">
                  <Button variant="ghost" disabled={busy} onClick={() => act(() => api.patch(`/parent/rewards/treats/${t.id}`, { active: !t.active }))}>{t.active ? "Pause" : "Show again"}</Button>
                  <Button variant="ghost" className="!text-rose-700" disabled={busy} onClick={() => act(() => api.delete(`/parent/rewards/treats/${t.id}`))} aria-label={`Remove ${t.title}`}><Trash2 className="h-4 w-4" aria-hidden /></Button>
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <SectionTitle>How each child is doing</SectionTitle>
      <div className="mb-4 flex flex-wrap gap-2" role="tablist" aria-label="Child">
        {data.children.map((c) => (
          <button
            key={c.id}
            role="tab"
            aria-selected={c.id === childId}
            onClick={() => setChildId(c.id)}
            className={`rounded-lg border-2 px-4 py-2 text-sm font-semibold ${c.id === childId ? "border-indigo-600 bg-indigo-600 text-white" : "border-slate-200 bg-white text-slate-800 hover:border-slate-300"}`}
          >
            {c.first_name} <Badge tone={c.id === childId ? "slate" : "amber"}>{c.available} ⭐</Badge>
          </button>
        ))}
      </div>
      {child && detail ? <RewardsView data={detail} who={child.first_name} /> : <Loading />}
    </>
  );
}
