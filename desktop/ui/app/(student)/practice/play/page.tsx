"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import clsx from "clsx";
import { api } from "@/lib/api";
import type { AnswerResult, Mark, ResultItem, RoundResults } from "@/lib/types";
import { optionText } from "@/lib/format";
import { Alert, Badge, Button, Card, Loading, ProgressBar } from "@/components/ui";
import { QuestionMarks } from "@/components/question-marks";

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
  const [marks, setMarks] = useState<Record<string, Mark[]>>({});
  const nextRef = useRef<HTMLButtonElement>(null);

  const finish = useCallback(async () => {
    try {
      await api.post(`/rounds/${roundId}/finish`);
      router.replace(`/results/?round=${roundId}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't finish.");
    }
  }, [roundId, router]);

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
      setResult(await api.post<AnswerResult>(`/rounds/${roundId}/answers`, { question_id: q.id, chosen: key }));
    } catch (e) {
      setChosen(null);
      setError(e instanceof Error ? e.message : "Couldn't save that answer.");
    } finally {
      setBusy(false);
    }
  }, [q, result, busy, roundId]);

  const next = useCallback(() => {
    if (index === todo.length - 1) { finish(); return; }
    setIndex((i) => i + 1);
    setChosen(null);
    setResult(null);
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

        <div className="mt-5 grid gap-2" role="group" aria-label="Answer choices">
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
            <Alert tone={result.is_correct ? "success" : "error"}>
              <p className="font-semibold">
                {result.is_correct ? "Correct!" : `Not quite. The answer is ${optionText(q.options, result.correct_answer)}`}
              </p>
              <p className="mt-1">{result.explanation}</p>
            </Alert>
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

      <p className="mt-3 text-xs text-slate-500">
        Tip: press {q.options.map((o) => o.key).join(", ")} to answer, and Enter for the next question.
      </p>
    </div>
  );
}
