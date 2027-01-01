"use client";

import { Flame, Star } from "lucide-react";
import type { RewardClaim, RewardEarned, RewardSummary } from "@/lib/types";
import { Badge, Button, Card, ProgressBar, SectionTitle } from "@/components/ui";
import { useCelebrate } from "@/components/celebration";

const STATUS: Record<RewardClaim["status"], { label: string; tone: "amber" | "emerald" | "slate" | "rose" }> = {
  requested: { label: "Waiting for your parent", tone: "amber" },
  given: { label: "Given", tone: "emerald" },
  declined: { label: "Not this time", tone: "rose" },
  cancelled: { label: "Cancelled", tone: "slate" },
};

/** A short "+3 stars" line (and any new badges) shown after an answer or a finished round. */
export function EarnedChip({ r }: { r?: RewardEarned | null }) {
  if (!r || (r.points <= 0 && r.badges.length === 0)) return null;
  return (
    <div className="mt-3 flex flex-wrap items-center gap-2 text-sm" aria-live="polite">
      {r.points > 0 && <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-3 py-1 font-semibold text-amber-900"><Star className="h-4 w-4" aria-hidden /> +{r.points}</span>}
      {r.badges.map((b) => (
        <span key={b.id} className="inline-flex items-center gap-1 rounded-full bg-indigo-100 px-3 py-1 font-semibold text-indigo-900">{b.emoji} New badge: {b.name}</span>
      ))}
    </div>
  );
}

export function earnedMessage(r?: RewardEarned | null): string | null {
  if (!r) return null;
  const parts: string[] = [];
  if (r.percent !== undefined && r.counted === false) {
    parts.push(r.why === "retry" ? `You scored ${r.percent}%. Retrying mistakes earns no stars, but it makes you stronger.`
      : `You scored ${r.percent}%. A test needs at least 5 questions to earn stars.`);
  } else if (r.percent !== undefined && r.stars) {
    parts.push(`You scored ${r.percent}% and earned ${r.stars} star${r.stars === 1 ? "" : "s"}!${r.why === "cap" ? " (That is the most test stars for one day.)" : ""}`);
  } else if (r.percent !== undefined) {
    parts.push(`You scored ${r.percent}%. Score 85% or more to earn a star.`);
  }
  if (r.streak_bonus) parts.push(`Streak bonus: +${r.streak_bonus} stars!`);
  if (r.badges.length) parts.push(`New badge${r.badges.length === 1 ? "" : "s"}: ${r.badges.map((b) => `${b.emoji} ${b.name}`).join(", ")}.`);
  return parts.length ? parts.join(" ") : null;
}

/** The rewards page body. A student gets buttons to ask for a treat; a parent sees the same page read only. */
export function RewardsView({
  data, who, onAsk, onCancel, busy,
}: { data: RewardSummary; who: string; onAsk?: (id: number) => void; onCancel?: (id: number) => void; busy?: boolean }) {
  const lv = data.level;
  const { celebrate } = useCelebrate();
  const h = data.how;
  return (
    <>
      {/* how to earn stars, first thing on the page, with the goals that are close */}
      <div className="mb-4 grid gap-4 lg:grid-cols-2">
        <Card className="border-amber-200 bg-amber-50/60">
          <p className="text-base font-semibold text-slate-900">⭐ How to earn stars</p>
          <ul className="mt-2 space-y-1.5 text-sm text-slate-800">
            <li><span aria-hidden>📝</span> Finish a round of {h.min_questions}+ questions: {h.tiers.map((t) => `${t.percent}% right = ${t.stars} ⭐`).join(", ")}</li>
            <li><span aria-hidden>🔥</span> Practise days in a row: {h.streaks.map((s) => `${s.days} days +${s.bonus}`).join(", ")}</li>
            <li><span aria-hidden>🏅</span> Every new badge: +{h.badge}</li>
            <li><span aria-hidden>🚩</span> Help fix a wrong question: +{h.report}</li>
          </ul>
        </Card>
        <Card className="border-indigo-200 bg-indigo-50/50">
          <p className="text-base font-semibold text-slate-900">🎯 Quick wins</p>
          {data.quick_wins && data.quick_wins.length > 0 ? (
            <ul className="mt-2 space-y-1.5 text-sm text-slate-800">
              {data.quick_wins.map((w, i) => <li key={i}><span aria-hidden className="mr-1.5">{w.emoji}</span>{w.text}</li>)}
            </ul>
          ) : <p className="mt-2 text-sm text-slate-700">You are doing great. Keep practising!</p>}
          {onAsk && (
            <Button variant="secondary" className="mt-3" onClick={() => celebrate({ stars: 1, badges: [{ emoji: "🏅", name: "Super learner" }] })}>Show me the magic ✨</Button>
          )}
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <div className="flex items-center gap-4">
            <span className="text-5xl" aria-hidden>{lv.emoji}</span>
            <div className="min-w-0 flex-1">
              <p className="text-sm text-slate-500">Level {lv.number}</p>
              <p className="text-xl font-semibold text-slate-900">{lv.name}</p>
              <div className="mt-2">
                <ProgressBar value={lv.percent} label="Progress to the next level" />
                <p className="mt-1 text-xs text-slate-600">
                  {lv.next_at === null ? "The top level!" : `${lv.next_at - data.lifetime} more star${lv.next_at - data.lifetime === 1 ? "" : "s"} to become a ${lv.next_name}`}
                </p>
              </div>
            </div>
            <div className="text-right">
              <p className="flex items-center justify-end gap-1 text-3xl font-bold text-amber-600"><Star className="h-7 w-7" aria-hidden />{data.available}</p>
              <p className="text-xs text-slate-500">{data.reserved > 0 ? `${data.reserved} held for a request` : "stars to spend"}</p>
            </div>
          </div>
        </Card>
        <Card>
          <p className="flex items-center gap-2 text-sm font-semibold text-slate-900"><Flame className="h-4 w-4 text-orange-500" aria-hidden /> Practice streak</p>
          <p className="mt-1 text-3xl font-bold text-slate-900">{data.streak.current} <span className="text-base font-medium text-slate-600">day{data.streak.current === 1 ? "" : "s"}</span></p>
          <p className="mt-1 text-xs text-slate-600">
            Best: {data.streak.best}. {data.streak.practised_today ? "Practised today." : data.streak.current > 0 ? `${who} can keep it going by practising today.` : "Practise today to start one."}
          </p>
          <div className="mt-3"><ProgressBar value={(100 * Math.min(data.today.stars, data.today.cap)) / data.today.cap} label="Stars from tests today" /></div>
          <p className="mt-1 text-xs text-slate-500">{data.today.stars} of {data.today.cap} test stars today</p>
        </Card>
      </div>

      <SectionTitle hint="Treats your parent has set. Ask for one when you have enough stars.">Treats</SectionTitle>
      {data.treats.length === 0 ? (
        <Card><p className="text-sm text-slate-600">No treats are set yet. A parent can add some on their Rewards page.</p></Card>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {data.treats.map((t) => (
            <li key={t.id}>
              <Card className="flex h-full flex-col justify-between gap-3">
                <div>
                  <p className="font-semibold text-slate-900">{t.title}</p>
                  <p className="mt-1 flex items-center gap-1 text-sm text-amber-700"><Star className="h-4 w-4" aria-hidden /> {t.cost}</p>
                </div>
                {onAsk && (
                  t.asked ? <Badge tone="amber">Asked: waiting for your parent</Badge>
                    : <Button variant={t.can_afford ? "primary" : "secondary"} disabled={!t.can_afford || busy} onClick={() => onAsk(t.id)}>
                        {t.can_afford ? "Ask for this" : `${t.cost - data.available} more star${t.cost - data.available === 1 ? "" : "s"} needed`}
                      </Button>
                )}
              </Card>
            </li>
          ))}
        </ul>
      )}

      {data.claims.length > 0 && (
        <>
          <SectionTitle>Asked for</SectionTitle>
          <ul className="space-y-2">
            {data.claims.map((c) => (
              <li key={c.id}>
                <Card className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="font-medium text-slate-900">{c.title} <span className="text-sm font-normal text-slate-500">· {c.cost} stars</span></p>
                    {c.note && <p className="text-sm text-slate-600">&ldquo;{c.note}&rdquo;</p>}
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge tone={STATUS[c.status].tone}>{STATUS[c.status].label}</Badge>
                    {onCancel && c.status === "requested" && <Button variant="ghost" onClick={() => onCancel(c.id)} disabled={busy}>Cancel</Button>}
                  </div>
                </Card>
              </li>
            ))}
          </ul>
        </>
      )}

      <SectionTitle hint={`${data.badges.filter((b) => b.earned_at).length} of ${data.badges.length} earned`}>Badges</SectionTitle>
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {data.badges.map((b) => (
          <li key={b.id}>
            <Card className={b.earned_at ? "border-indigo-300 bg-indigo-50/40" : "opacity-60"}>
              <div className="flex items-start gap-3">
                <span className={`text-3xl ${b.earned_at ? "" : "grayscale"}`} aria-hidden>{b.emoji}</span>
                <div>
                  <p className="font-semibold text-slate-900">{b.name}</p>
                  <p className="text-sm text-slate-600">{b.text}</p>
                  <p className="mt-1 text-xs text-slate-500">{b.earned_at ? `Earned ${b.earned_at.slice(0, 10)}` : "Not yet"}</p>
                </div>
              </div>
            </Card>
          </li>
        ))}
      </ul>

      {data.recent.length > 0 && (
        <>
          <SectionTitle>Recent bonuses</SectionTitle>
          <Card>
            <ul className="divide-y divide-slate-100 text-sm">
              {data.recent.map((e, i) => (
                <li key={i} className="flex items-center justify-between py-2">
                  <span className="text-slate-800">{e.label}{e.detail ? `: ${e.detail}` : ""} <span className="text-slate-400">· {e.day}</span></span>
                  <span className={e.points < 0 ? "font-semibold text-slate-600" : "font-semibold text-amber-700"}>{e.points > 0 ? "+" : ""}{e.points}</span>
                </li>
              ))}
            </ul>
          </Card>
        </>
      )}

      <SectionTitle>How stars work</SectionTitle>
      <Card>
        <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">
          <li>Finish a test of {data.how.min_questions} or more questions and score well: {data.how.tiers.map((t) => `${t.percent}% or more is ${t.stars} star${t.stars === 1 ? "" : "s"}`).join(", ")}. Unanswered questions count as not right.</li>
          <li>Retrying only your mistakes earns no stars, and test stars stop at {data.how.cap} a day.</li>
          <li>Practise days in a row for streak bonuses: {data.how.streaks.map((s) => `${s.days} days +${s.bonus}`).join(", ")}.</li>
          <li>Each new badge earns {data.how.badge} stars.</li>
          <li>Each report about a wrong or out-of-syllabus question that the app owner accepts earns {data.how.report} stars.</li>
        </ul>
      </Card>
    </>
  );
}
