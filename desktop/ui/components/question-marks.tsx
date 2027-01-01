"use client";

import { useState } from "react";
import clsx from "clsx";
import { api } from "@/lib/api";
import type { Mark } from "@/lib/types";
import { Alert, Button } from "./ui";

export const MARKS: { mark: Mark; emoji: string; label: string; help: string }[] = [
  { mark: "important", emoji: "⭐", label: "Important", help: "This is important to remember" },
  { mark: "revisit", emoji: "🔁", label: "Revisit", help: "I want to come back to this one" },
  { mark: "favourite", emoji: "❤️", label: "Favourite", help: "I like this question" },
  { mark: "dont_know", emoji: "🤔", label: "Don't know", help: "I didn't know this" },
  { mark: "out_of_syllabus", emoji: "🚫", label: "Not in syllabus", help: "This isn't in what we are taught" },
  { mark: "incorrect", emoji: "⚠️", label: "Incorrect", help: "I think this question or its answer is wrong" },
];

const emojiOf = (m: Mark) => MARKS.find((x) => x.mark === m)!;
// Three buttons are always shown; the rest are under "More" (they stay shown once pressed)
const MAIN_MARKS: Mark[] = ["revisit", "favourite", "incorrect"];

/** The marks someone put on a question, shown but not changeable (a parent's view). */
export function MarkChips({ marks }: { marks: Mark[] }) {
  if (!marks.length) return null;
  return (
    <p className="mt-2 flex flex-wrap gap-1.5 text-xs text-slate-600" aria-label="Marks the student gave this question">
      {marks.map((m) => (
        <span key={m} className="rounded-full bg-slate-100 px-2 py-0.5">{emojiOf(m).emoji} {emojiOf(m).label}</span>
      ))}
    </p>
  );
}

/**
 * Small emoji buttons to mark a question. Marking "Incorrect" opens a box to say what is wrong; the
 * report is sent to the app owner. Each press is saved straight away.
 */
export function QuestionMarks({
  questionId, marks, onChange, roundId,
}: { questionId: string; marks: Mark[]; onChange: (marks: Mark[]) => void; roundId?: number }) {
  const [busy, setBusy] = useState<Mark | null>(null);
  const [reporting, setReporting] = useState(false);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [thanks, setThanks] = useState(false);
  const [more, setMore] = useState(false);

  async function toggle(mark: Mark) {
    setError("");
    setThanks(false);
    if (mark === "incorrect" && !marks.includes("incorrect")) {
      setReporting((r) => !r);
      return;
    }
    setBusy(mark);
    try {
      const path = `/questions/${encodeURIComponent(questionId)}/marks/${mark}${roundId && !marks.includes(mark) ? `?round_id=${roundId}` : ""}`;
      const r = marks.includes(mark) ? await api.delete<{ marks: Mark[] }>(path) : await api.put<{ marks: Mark[] }>(path);
      onChange(r.marks);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't save that.");
    } finally {
      setBusy(null);
    }
  }

  async function send() {
    setError("");
    setBusy("incorrect");
    try {
      const r = await api.post<{ marks: Mark[] }>(`/questions/${encodeURIComponent(questionId)}/report`, { text, round_id: roundId ?? null });
      onChange(r.marks);
      setReporting(false);
      setText("");
      setThanks(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't send that.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="mt-4 border-t border-slate-100 pt-3">
      <p className="mb-2 text-xs text-slate-500">Mark this question</p>
      <div className="flex flex-wrap gap-1.5" role="group" aria-label="Mark this question">
        {MARKS.filter((m) => more || MAIN_MARKS.includes(m.mark) || marks.includes(m.mark)).map(({ mark, emoji, label, help }) => {
          const on = marks.includes(mark) || (mark === "incorrect" && reporting);
          return (
            <button
              key={mark}
              type="button"
              onClick={() => toggle(mark)}
              disabled={busy !== null}
              aria-pressed={marks.includes(mark)}
              title={help}
              className={clsx(
                "inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-medium transition-colors",
                "disabled:opacity-60",
                on ? "border-indigo-500 bg-indigo-50 text-indigo-900" : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50",
              )}
            >
              <span aria-hidden>{emoji}</span>
              <span>{label}</span>
            </button>
          );
        })}
        {!more && MARKS.some((m) => !MAIN_MARKS.includes(m.mark) && !marks.includes(m.mark)) && (
          <button type="button" onClick={() => setMore(true)} aria-expanded={false}
            className="inline-flex items-center rounded-full border border-dashed border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-600 hover:bg-slate-50">
            More…
          </button>
        )}
      </div>

      {reporting && (
        <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3">
          <label htmlFor={`report-${questionId}`} className="block text-sm font-medium text-amber-950">
            What is wrong with this question?
          </label>
          <p className="mt-0.5 text-xs text-amber-900">
            Say what you think is wrong and what the right answer should be. The app owner reads every report.
          </p>
          <textarea
            id={`report-${questionId}`}
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={4}
            maxLength={2000}
            className="mt-2 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30"
            placeholder="For example: the book says the answer is B, because …"
          />
          <div className="mt-2 flex items-center gap-2">
            <Button onClick={send} loading={busy === "incorrect"} disabled={text.trim().length < 5}>Send report</Button>
            <Button variant="secondary" onClick={() => { setReporting(false); setError(""); }} disabled={busy !== null}>Cancel</Button>
            <span className="ml-auto text-xs text-slate-500">{text.length}/2000</span>
          </div>
        </div>
      )}
      {thanks && <Alert tone="success" className="mt-3">Thank you. The app owner will look at this question.</Alert>}
      {error && <Alert tone="error" className="mt-3">{error}</Alert>}
    </div>
  );
}
