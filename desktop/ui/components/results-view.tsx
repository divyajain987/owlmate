import { CheckCircle2, MinusCircle, XCircle } from "lucide-react";
import type { ReactNode } from "react";
import { useState } from "react";
import type { Mark, RoundResults } from "@/lib/types";
import { cheer, optionText } from "@/lib/format";
import { Badge, Card, SectionTitle } from "./ui";
import { MarkChips, QuestionMarks } from "./question-marks";

/** The score and a question-by-question review. `whose` is "Your" for a student, "Aarav's" for a parent. */
export function ResultsView({
  r, whose, showCheer, actions, markable = false,
}: { r: RoundResults; whose: string; showCheer: boolean; actions?: ReactNode; markable?: boolean }) {
  // The student can mark or report a question after seeing the answer; a parent only sees the marks.
  const [marks, setMarks] = useState<Record<string, Mark[]>>(() => Object.fromEntries(r.items.map((i) => [i.id, i.my_marks ?? []])));
  return (
    <>
      <Card>
        <p className="text-sm text-slate-500">
          {r.chapter.title}{r.kind === "retry_wrong" ? " · Retry round" : ""}
        </p>
        <p className="mt-1 text-5xl font-semibold tabular-nums text-slate-900">
          {r.correct}<span className="text-slate-400"> / {r.total}</span>
        </p>
        <p className="mt-1 text-sm text-slate-700">
          {r.percent}%{showCheer && ` · ${cheer(r.percent)}`}
          {r.answered < r.total && <span className="text-slate-500"> · {r.total - r.answered} skipped</span>}
        </p>
        {actions && <div className="mt-5 flex flex-wrap gap-2">{actions}</div>}
      </Card>

      <SectionTitle>Review</SectionTitle>
      <ul className="space-y-3">
        {r.items.map((i) => {
          const skipped = i.chosen === null;
          const Icon = skipped ? MinusCircle : i.is_correct ? CheckCircle2 : XCircle;
          const tone = skipped ? "text-slate-400" : i.is_correct ? "text-emerald-600" : "text-rose-600";
          return (
            <li key={i.id}>
              <Card>
                <div className="flex gap-3">
                  <Icon className={`mt-0.5 h-5 w-5 shrink-0 ${tone}`} aria-label={skipped ? "Skipped" : i.is_correct ? "Correct" : "Wrong"} />
                  <div className="min-w-0 flex-1">
                    <Badge tone="indigo">{i.sub_topic}</Badge>
                    <p className="mt-2 font-medium text-slate-900">{i.stem}</p>
                    {i.options.length === 0 ? (
                      <div className="mt-2 text-sm text-slate-700">
                        <p>
                          {whose} answer: {skipped ? <em>skipped</em> : i.written?.text ? <span className="whitespace-pre-wrap">{i.written.text}</span> : <em>left empty</em>}
                        </p>
                        {!skipped && i.written && <p className="mt-1">Marks: <strong>{i.written.awarded ?? 0} of {i.written.marks}</strong> (self-marked)</p>}
                        <p className="mt-1">Model answer: <span className="whitespace-pre-wrap font-medium text-slate-900">{i.correct_answer}</span></p>
                        {i.marking_rubric && i.marking_rubric.length > 0 && (
                          <ul className="mt-1 list-disc pl-5 text-slate-600">
                            {i.marking_rubric.map((p) => <li key={p.point}>{p.point} ({p.marks})</li>)}
                          </ul>
                        )}
                      </div>
                    ) : (
                      <>
                        <p className="mt-2 text-sm text-slate-700">
                          {whose} answer: {skipped ? <em>skipped</em> : <strong>{optionText(i.options, i.chosen!)}</strong>}
                        </p>
                        {!i.is_correct && (
                          <p className="mt-1 text-sm text-slate-700">Correct answer: <strong>{optionText(i.options, i.correct_answer)}</strong></p>
                        )}
                      </>
                    )}
                    <p className="mt-2 text-sm text-slate-500">{i.explanation}</p>
                    {markable ? (
                      <QuestionMarks questionId={i.id} roundId={r.round_id} marks={marks[i.id] ?? []} onChange={(m) => setMarks((all) => ({ ...all, [i.id]: m }))} />
                    ) : (
                      <MarkChips marks={marks[i.id] ?? []} />
                    )}
                  </div>
                </div>
              </Card>
            </li>
          );
        })}
      </ul>
    </>
  );
}
