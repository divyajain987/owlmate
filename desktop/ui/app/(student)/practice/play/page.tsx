"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import clsx from "clsx";
import { api } from "@/lib/api";
import type { AnswerResult, Mark, ResultItem, RoundResults, WrittenMarked, WrittenReveal } from "@/lib/types";
import { optionText } from "@/lib/format";
import { Alert, Badge, Button, Card, Loading, ProgressBar } from "@/components/ui";
import { QuestionMarks } from "@/components/question-marks";
import { EarnedChip, earnedMessage } from "@/components/rewards-view";
import { useCelebrate } from "@/components/celebration";
import { setFlash } from "@/lib/flash";
import type { RewardEarned } from "@/lib/types";

export default function PlayPage() {
  const roundId = Number(useSearchParams().get("round"));
  const router = useRouter();

  const [round, setRound] = useState<RoundResults | null>(null);
  const [todo, setTodo] = useState<ResultItem[]>([]);
  const [index, setIndex] = useState(0);
  const [chosen, setChosen] = useState<string | null>(null);
  const [result, setResult] = useState<AnswerResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [text, setText] = useState("");                       // a written answer in progress
  const [reveal, setReveal] = useState<WrittenReveal | null>(null);
  const [awarded, setAwarded] = useState<number | null>(null);
  const [earned, setEarned] = useState<RewardEarned | null>(null);   // stars from the answer just given
  const [marks, setMarks] = useState<Record<string, Mark[]>>({});
  const nextRef = useRef<HTMLButtonElement>(null);

  const { celebrate } = useCelebrate();
  const finish = useCallback(async () => {
    try {
      const done = await api.post<{ rewards: RewardEarned | null }>(`/rounds/${roundId}/finish`);
      const msg = earnedMessage(done.rewards);
      if (msg) setFlash(msg);
      if (done.rewards) celebrate({ stars: done.rewards.stars ?? done.rewards.points, badges: done.rewards.badges, streakBonus: done.rewards.streak_bonus });
      router.replace(`/results/?round=${roundId}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't finish.");
    }
  }, [roundId, router, celebrate]);

  // a badge or a streak bonus that comes with an answer
  useEffect(() => {
    if (earned && (earned.badges.length > 0 || earned.streak_bonus)) celebrate({ badges: earned.badges, streakBonus: earned.streak_bonus });
  }, [earned, celebrate]);

  // Load the round; after a page reload this resumes at the first unanswered question.
  useEffect(() => {
    if (!roundId) { router.replace("/practice/"); return; }
    api.get<RoundResults>(`/rounds/${roundId}`)
      .then((r) => {
        if (r.finished_at) { router.replace(`/results/?round=${roundId}`); return; }
        const pending = r.items.filter((i) => i.chosen === null);
        setRound(r);
        setTodo(pending);
        setMarks(Object.fromEntries(r.items.map((i) => [i.id, i.my_marks ?? []])));
        if (!pending.length) finish();
      })
      .catch((e) => setError(e.message));
  }, [roundId, router, finish]);

  const q = todo[index];

  const choose = useCallback(async (key: string) => {
    if (!q || result || busy) return;
    setBusy(true);
    setChosen(key);
    setError("");
    try {
      const got = await api.post<AnswerResult>(`/rounds/${roundId}/answers`, { question_id: q.id, chosen: key });
      setResult(got);
      setEarned(got.rewards ?? null);
    } catch (e) {
      setChosen(null);
      setError(e instanceof Error ? e.message : "Couldn't save that answer.");
    } finally {
      setBusy(false);
    }
  }, [q, result, busy, roundId]);

  async function checkWritten(onPaper = false) {
    if (!q || busy) return;
    setBusy(true);
    setError("");
    try {
      const r = await api.post<WrittenReveal>(`/rounds/${roundId}/written`, { question_id: q.id, text: onPaper ? "" : text, on_paper: onPaper });
      setReveal(r);
      if (r.auto) {  // the app marked it by the answer key
        setAwarded(r.awarded ?? 0);
        setEarned(r.rewards ?? null);
        setResult({ is_correct: !!r.is_correct, correct_answer: r.model_answer, explanation: r.explanation });
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't save that answer.");
    } finally {
      setBusy(false);
    }
  }

  async function markWritten(value: number) {
    if (!q || busy) return;
    setBusy(true);
    setError("");
    try {
      const r = await api.post<WrittenMarked>(`/rounds/${roundId}/written/mark`, { question_id: q.id, awarded: value });
      setAwarded(r.awarded);
      setEarned(r.rewards ?? null);
      setResult({ is_correct: r.is_correct, correct_answer: r.model_answer, explanation: r.explanation });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't save your marks.");
    } finally {
      setBusy(false);
    }
  }

  const next = useCallback(() => {
    if (index === todo.length - 1) { finish(); return; }
    setIndex((i) => i + 1);
    setChosen(null);
    setResult(null);
    setText("");
    setReveal(null);
    setAwarded(null);
    setEarned(null);
  }, [index, todo.length, finish]);

  // After an answer, put the cursor on "Next" so Enter moves on.
  useEffect(() => { if (result) nextRef.current?.focus(); }, [result]);

  // Keys A–D answer; Enter moves on (unless a button already has the focus and will handle it).
  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      if (ev.metaKey || ev.ctrlKey || ev.altKey || !q) return;
      // typing in the report box must not pick answers or move on
      const t = ev.target;
      if (t instanceof HTMLTextAreaElement || t instanceof HTMLInputElement || t instanceof HTMLSelectElement) return;
      const k = ev.key.toUpperCase();
      if (!result && q.options.some((o) => o.key === k)) { ev.preventDefault(); choose(k); }
      else if (result && ev.key === "Enter" && !(document.activeElement instanceof HTMLButtonElement) && !ev.repeat) {
        ev.preventDefault();
        next();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [q, result, choose, next]);

  if (error && !round) return <Alert tone="error">{error}</Alert>;
  if (!round || !q) return <Loading />;

  const done = round.answered + index;
  const isTrueFalse = q.type === "true_false";
  const isWritten = q.type === "short" || q.type === "long" || q.type === "fill_blank";
  const step = q.marks <= 5 ? 0.5 : 1;
  const markChoices = Array.from({ length: Math.floor(q.marks / step) + 1 }, (_, n) => n * step);
  const last = index === todo.length - 1;

  return (
    <div className="mx-auto max-w-2xl">
      <p className="text-sm text-slate-500">
        {round.chapter.title}{round.kind === "retry_wrong" ? " · Retrying wrong answers" : ""}
      </p>
      <p className="mb-2 text-sm font-medium text-slate-700">Question {done + 1} of {round.total}</p>
      <ProgressBar value={(100 * done) / round.total} label="Progress through this round" />

      <Card className="mt-5">
        <div className="mb-3 flex flex-wrap gap-2">
          <Badge tone="indigo">{q.sub_topic}</Badge>
          <Badge>{q.difficulty}</Badge>
        </div>
        <h1 className="text-xl font-semibold leading-snug text-slate-900">{q.stem}</h1>
        {isTrueFalse && (
          <p className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
            Think of your reason first, then choose. The explanation will show a model reason.
          </p>
        )}

        {isWritten && (
          <div className="mt-5">
            <label htmlFor="written" className="text-sm font-medium text-slate-800">
              Write your answer ({q.marks} mark{q.marks === 1 ? "" : "s"})
            </label>
            <textarea
              id="written"
              value={text}
              onChange={(e) => setText(e.target.value)}
              disabled={!!reveal}
              rows={q.type === "long" ? 8 : 3}
              maxLength={4000}
              className="mt-2 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30 disabled:bg-slate-50"
              placeholder="Write it as you would in the exam. You can leave it empty if you don't know."
            />
            {!reveal && (
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <Button onClick={() => checkWritten(false)} loading={busy}>Check my answer</Button>
                {/^g6-(hin|san)/.test(q.id) && (
                  <Button variant="secondary" disabled={busy} onClick={() => checkWritten(true)}>✍️ I wrote it on paper</Button>
                )}
              </div>
            )}
            {!reveal && /^g6-(hin|san)/.test(q.id) && (
              <p className="mt-2 text-xs text-slate-600">⌨️ Tip: add the Hindi keyboard in your device settings, or write it on paper and check it against the model answer.</p>
            )}
            {reveal && (
              <div className="mt-4 rounded-lg border border-indigo-200 bg-indigo-50/60 p-4 text-sm" aria-live="polite">
                <p className="font-semibold text-slate-900">Model answer</p>
                <p className="mt-1 whitespace-pre-wrap text-slate-800">{reveal.model_answer}</p>
                {reveal.marking_rubric.length > 0 && (
                  <>
                    <p className="mt-3 font-semibold text-slate-900">Marking points</p>
                    <ul className="mt-1 list-disc pl-5 text-slate-800">
                      {reveal.marking_rubric.map((p) => <li key={p.point}>{p.point} ({p.marks} mark{p.marks === 1 ? "" : "s"})</li>)}
                    </ul>
                  </>
                )}
                {!result && reveal.auto === false && (
                  <div className="mt-4">
                    <p className="font-semibold text-slate-900">Compare with the model answer. How many marks would you give yourself?</p>
                    <div role="group" aria-label="Your marks" className="mt-2 flex flex-wrap gap-2">
                      {markChoices.map((m) => (
                        <button
                          key={m}
                          onClick={() => markWritten(m)}
                          disabled={busy}
                          className="rounded-lg border-2 border-slate-300 bg-white px-3 py-1.5 text-sm font-semibold text-slate-800 hover:border-indigo-500 hover:bg-indigo-50 disabled:opacity-50"
                        >
                          {m}
                        </button>
                      ))}
                    </div>
                    <p className="mt-2 text-xs text-slate-600">Be honest: this is for you. Half the marks or more counts as right in your progress.</p>
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        <div className={clsx("mt-5 grid gap-2 [@media(max-height:500px)]:mt-3 [@media(max-height:500px)]:grid-cols-2", isWritten && "hidden")} role="group" aria-label="Answer choices">
          {q.options.map((o) => {
            const isRight = result && o.key === result.correct_answer;
            const isWrong = result && o.key === chosen && !result.is_correct;
            return (
              <button
                key={o.key}
                onClick={() => choose(o.key)}
                disabled={!!result || busy}
                aria-pressed={chosen === o.key}
                className={clsx(
                  "flex items-start gap-3 rounded-lg border-2 px-4 py-3 text-left text-sm transition-colors",
                  !result && "border-slate-200 bg-white hover:border-indigo-400 hover:bg-indigo-50",
                  isRight && "border-emerald-500 bg-emerald-50",
                  isWrong && "border-rose-500 bg-rose-50",
                  result && !isRight && !isWrong && "border-slate-200 bg-white opacity-70",
                )}
              >
                <span className={clsx(
                  "flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold",
                  isRight ? "bg-emerald-600 text-white" : isWrong ? "bg-rose-600 text-white" : "bg-slate-100 text-slate-700",
                )}>{o.key}</span>
                <span className="pt-0.5 text-slate-900">{o.text}</span>
              </button>
            );
          })}
        </div>

        {error && <Alert tone="error" className="mt-4">{error}</Alert>}

        {result && (
          <div className="mt-5" aria-live="polite">
            <Alert tone={result.is_correct ? "success" : "info"}>
              <p className="font-semibold">
                {isWritten
                  ? `${result.is_correct ? "🌟" : "💪"} ${reveal?.auto === false ? "You gave yourself" : "You got"} ${awarded ?? 0} of ${q.marks}. ${result.is_correct ? "Well done!" : "Good try! Read the model answer, and you will get it next time."}`
                  : result.is_correct ? "🌟 Correct!" : `💪 Good try! The answer is ${optionText(q.options, result.correct_answer)}`}
              </p>
              {isWritten && reveal?.auto && (
                <p className="mt-1 text-xs">
                  Marked by comparing with the answer key{reveal.confidence === "rough" ? ", which is rough for a long answer" : ""}.
                  {reveal.missed && reveal.missed.length > 0 && (awarded ?? 0) < q.marks ? ` Key words you missed: ${reveal.missed.join(", ")}.` : ""}
                  {" "}Think these marks are wrong? Press <span className="font-semibold">Incorrect</span> below and tell us why.
                </p>
              )}
              {!isWritten || result.explanation.length > 0 ? <p className="mt-1">{result.explanation}</p> : null}
            </Alert>
            <EarnedChip r={earned} />
            <Button ref={nextRef} onClick={next} className="mt-4">{last ? "See my results" : "Next question"}</Button>
          </div>
        )}

        <QuestionMarks
          key={q.id}
          questionId={q.id}
          roundId={roundId}
          marks={marks[q.id] ?? []}
          onChange={(m) => setMarks((all) => ({ ...all, [q.id]: m }))}
        />
      </Card>

      <p className="mt-3 text-xs text-slate-500 [@media(pointer:coarse)]:hidden">
        {isWritten ? "Tip: write your answer and press Check: the app marks it against the answer key." : `Tip: press ${q.options.map((o) => o.key).join(", ")} to answer, and Enter for the next question.`}
      </p>
    </div>
  );
}
