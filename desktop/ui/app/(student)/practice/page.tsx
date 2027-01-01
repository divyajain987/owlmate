"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import clsx from "clsx";
import { FileUp } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { nextGoal, pct, subjectLook } from "@/lib/format";
import type { Chapter, Difficulty, DifficultyChoice, Progress, QGroup, QtypeChoice, RoundStart, TopicMatch } from "@/lib/types";
import { Alert, Badge, Button, Card, EmptyState, Loading, PageHeader, ProgressBar, ResetSelections, SectionTitle } from "@/components/ui";

const LEVELS: { value: DifficultyChoice; label: string; help: string }[] = [
  { value: "any", label: "Any", help: "A mix of levels, in random order" },
  { value: "easy", label: "Easy", help: "Direct questions" },
  { value: "medium", label: "Medium", help: "Use what you know" },
  { value: "hard", label: "Hard", help: "Think it through" },
];
const QTYPES: { value: QtypeChoice; label: string; help: string }[] = [
  { value: "all", label: "All", help: "Every kind of question" },
  { value: "objective", label: "Objective (multiple choice)", help: "Pick the right option, or true or false" },
  { value: "short", label: "Short answer", help: "Written questions worth 1 or 2 marks: write, then check" },
  { value: "long", label: "Long answer", help: "Written questions worth 3 marks or more: write a full answer, then check" },
];
const GROUPS: QGroup[] = ["objective", "short", "long"];
const LEVEL_KEYS: Difficulty[] = ["easy", "medium", "hard"];
const COUNTS = [5, 10, 20, 30, 50];

/** How many questions of this level and kind a topic has. */
function countOf(c: Chapter, level: DifficultyChoice, qtype: QtypeChoice): number {
  const levels = level === "any" ? LEVEL_KEYS : [level];
  const groups = qtype === "all" ? GROUPS : [qtype];
  return levels.reduce((n, d) => n + groups.reduce((m, g) => m + (c.counts?.[d]?.[g] ?? 0), 0), 0);
}

export default function PracticePage() {
  const { me } = useAuth();
  const router = useRouter();
  const [data, setData] = useState<{ chapters: Chapter[]; progress: Progress } | null>(null);
  const [subject, setSubject] = useState<string | null>(null);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [level, setLevel] = useState<DifficultyChoice>("any");
  const [qtype, setQtype] = useState<QtypeChoice>("all");
  const [count, setCount] = useState<number | "all">(10);
  const [starting, setStarting] = useState(false);
  const [showMore, setShowMore] = useState(false);
  const [error, setError] = useState("");
  const [resetKey, setResetKey] = useState(0); // remounts the topic-list box so its typed text is cleared too

  useEffect(() => {
    Promise.all([api.get<Chapter[]>("/chapters"), api.get<Progress>("/progress")])
      .then(([chapters, progress]) => setData({ chapters, progress }))
      .catch((e) => setError(e.message));
  }, []);

  const subjects = useMemo(() => {
    const m = new Map<string, { subject: string; name: string; chapters: Chapter[] }>();
    for (const c of data?.chapters ?? []) {
      const e = m.get(c.subject) ?? { subject: c.subject, name: c.subject_name, chapters: [] };
      e.chapters.push(c);
      m.set(c.subject, e);
    }
    return [...m.values()];
  }, [data]);

  if (error && !data) return <Alert tone="error">{error}</Alert>;
  if (!data || me?.role !== "child") return <Loading />;

  const byKey = Object.fromEntries(data.progress.chapters.map((c) => [c.key, c]));
  const current = subjects.find((s) => s.subject === subject) ?? null;

  const chosen = (current?.chapters ?? []).filter((c) => picked.has(c.key));
  const available = chosen.reduce((n, c) => n + countOf(c, level, qtype), 0);
  const willAsk = count === "all" ? available : Math.min(count, available);

  function pickSubject(s: string | null) {
    setSubject(s);
    setPicked(new Set());
    setLevel("any");
    setQtype("all");
    setError("");
  }
  function resetSelections() {
    setSubject(null);
    setPicked(new Set());
    setLevel("any");
    setQtype("all");
    setCount(10);
    setResetKey((k) => k + 1);
    setError("");
  }
  /** A quick round: up to three topics of the subject that were practised least or went worst, ten questions of any kind. */
  async function quickStart(s: { subject: string; chapters: Chapter[] }) {
    const pool = s.chapters.filter((c) => c.practice_count > 0);
    const rank = (c: Chapter) => [byKey[c.key]?.rounds ?? 0, byKey[c.key]?.best_percent ?? 0];
    const keys = [...pool].sort((a, b) => rank(a)[0] - rank(b)[0] || rank(a)[1] - rank(b)[1]).slice(0, 3).map((c) => c.key);
    if (!keys.length) { setError("There are no questions in this subject yet."); return; }
    setStarting(true); setError("");
    try {
      const round = await api.post<RoundStart>("/rounds", { chapter_keys: keys, difficulty: "any", qtype: "all", count: 10 });
      router.push(`/practice/play/?round=${round.round_id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't start.");
      setStarting(false);
    }
  }
  function toggle(key: string) {
    setPicked((p) => {
      const n = new Set(p);
      if (n.has(key)) n.delete(key); else n.add(key);
      return n;
    });
  }

  async function start() {
    setStarting(true);
    setError("");
    try {
      const round = await api.post<RoundStart>("/rounds", {
        chapter_keys: chosen.map((c) => c.key),
        difficulty: level,
        qtype,
        count: count === "all" ? null : count,
      });
      router.push(`/practice/play/?round=${round.round_id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't start.");
      setStarting(false);
    }
  }

  if (!subjects.length) {
    return (
      <>
        <PageHeader title={`Hi ${me.profile.first_name}!`} />
        <EmptyState title={`No Grade ${me.profile.grade} chapters yet`}>
          Chapters appear here when question files for your grade are added to the data folder.
        </EmptyState>
      </>
    );
  }

  // ---- step 1: the subject -------------------------------------------------------------------
  if (!current) {
    const bySubject = Object.fromEntries(data.progress.subjects.map((s) => [s.subject, s]));
    return (
      <>
        <PageHeader
          title={`Hi ${me.profile.first_name}! What shall we practise today?`}
          description="Press Practise now for a quick round of 10 questions, or choose your own topics."
        />
        {error && <Alert tone="error" className="mb-4">{error}</Alert>}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {subjects.map((s) => {
            const p = bySubject[s.subject];
            const total = s.chapters.reduce((n, c) => n + c.practice_count, 0);
            const look = subjectLook(s.subject);
            const goal = nextGoal(p?.mastered ?? 0);
            return (
              <div key={s.subject} className="flex flex-col rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <div className="flex items-center gap-3">
                  <span aria-hidden className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-xl text-2xl font-bold ${look.tile}`}>{look.icon}</span>
                  <h2 className="text-lg font-semibold text-slate-900">{s.name}</h2>
                </div>
                <div className="mt-3">
                  <ProgressBar value={goal.done * 10} label={`${s.name}: ${goal.text}`} />
                  <p className="mt-1 text-xs text-slate-600">🎯 {goal.text}</p>
                </div>
                <div className="mt-4 flex flex-wrap gap-2">
                  <Button onClick={() => quickStart(s)} loading={starting} disabled={total === 0}>Practise now</Button>
                  <Button variant="secondary" onClick={() => pickSubject(s.subject)}>Choose topics</Button>
                </div>
              </div>
            );
          })}
        </div>
      </>
    );
  }

  // ---- step 2: the topics --------------------------------------------------------------------
  const allPicked = current.chapters.every((c) => picked.has(c.key));
  const levelCount = (c: Chapter) => countOf(c, level, qtype);

  return (
    <>
      <PageHeader
        title={`${current.name}: pick your topics`}
        description="Tick one or more topics, then press Start practice."
      />
      {error && <Alert tone="error" className="mb-4">{error}</Alert>}

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Button variant="ghost" onClick={() => pickSubject(null)}>← Change subject</Button>
        <Button variant="secondary" onClick={() => setPicked(new Set(allPicked ? [] : current.chapters.map((c) => c.key)))}>
          {allPicked ? "Clear all" : "Select all topics"}
        </Button>
        <span className="text-sm text-slate-600">{chosen.length} of {current.chapters.length} selected</span>
        <ResetSelections onReset={resetSelections} className="ml-auto" />
      </div>

      <ul className="grid gap-2 sm:grid-cols-2" aria-label="Topics">
        {current.chapters.map((c) => {
          const on = picked.has(c.key);
          const p = byKey[c.key];
          const n = levelCount(c);
          return (
            <li key={c.key}>
              <label
                className={clsx(
                  "flex cursor-pointer items-start gap-3 rounded-xl border-2 bg-white p-4 transition-colors",
                  on ? "border-indigo-500 bg-indigo-50/50" : "border-slate-200 hover:border-slate-300",
                  n === 0 && "opacity-50",
                )}
              >
                <input
                  type="checkbox"
                  className="mt-1 h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                  checked={on}
                  onChange={() => toggle(c.key)}
                  disabled={c.practice_count === 0}
                />
                <span className="min-w-0">
                  <span className="block text-xs font-medium uppercase tracking-wide text-slate-500">Chapter {c.chapter_no}</span>
                  <span className="block font-semibold text-slate-900">{c.title}</span>
                  <span className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-600">
                    <span>{n} {level === "any" ? "" : `${level} `}{qtype === "all" ? "" : `${qtype} `}question{n === 1 ? "" : "s"}</span>
                    {p?.rounds ? <Badge tone="emerald">Best {pct(p.best_percent)}</Badge> : null}
                  </span>
                </span>
              </label>
            </li>
          );
        })}
      </ul>

      <div className="mt-6 flex flex-wrap items-center gap-3">
        <Button variant="secondary" onClick={() => setShowMore((m) => !m)} aria-expanded={showMore}>{showMore ? "Hide options" : "More options"}</Button>
        <span className="text-sm text-slate-600">
          {LEVELS.find((l) => l.value === level)!.label} level · {qtype === "all" ? "all kinds of question" : QTYPES.find((t) => t.value === qtype)!.label.toLowerCase()} · {count === "all" ? "all the questions" : `${count} questions`}
        </span>
      </div>

      {showMore && (<div className="mt-2">
      <TopicList
        key={resetKey}
        subject={current.subject}
        chapters={current.chapters}
        onSuggest={(keys) => setPicked(new Set(keys))}
      />
      <SectionTitle hint="Any mixes all levels and shows the questions in random order">How hard?</SectionTitle>
      <div role="radiogroup" aria-label="Difficulty" className="flex flex-wrap gap-2">
        {LEVELS.map((l) => (
          <button
            key={l.value}
            role="radio"
            aria-checked={level === l.value}
            onClick={() => setLevel(l.value)}
            title={l.help}
            className={clsx(
              "rounded-lg border-2 px-4 py-2 text-sm font-semibold transition-colors",
              level === l.value ? "border-indigo-600 bg-indigo-600 text-white" : "border-slate-200 bg-white text-slate-800 hover:border-slate-300",
            )}
          >
            {l.label}
          </button>
        ))}
      </div>

      <SectionTitle hint="Every answer is marked for you. For short and long answers you write, then press Check">
        What kind of questions?
      </SectionTitle>
      <div role="radiogroup" aria-label="Kind of question" className="flex flex-wrap gap-2">
        {QTYPES.map((t) => {
          const n = chosen.reduce((sum, c) => sum + countOf(c, level, t.value), 0);
          return (
            <button
              key={t.value}
              role="radio"
              aria-checked={qtype === t.value}
              onClick={() => setQtype(t.value)}
              title={t.help}
              className={clsx(
                "rounded-lg border-2 px-4 py-2 text-sm font-semibold transition-colors",
                qtype === t.value ? "border-indigo-600 bg-indigo-600 text-white" : "border-slate-200 bg-white text-slate-800 hover:border-slate-300",
                chosen.length > 0 && n === 0 && qtype !== t.value && "opacity-50",
              )}
            >
              {t.label}{chosen.length > 0 && <span className="ml-1 font-normal opacity-80">({n})</span>}
            </button>
          );
        })}
      </div>

      <SectionTitle>How many questions?</SectionTitle>
      <div role="radiogroup" aria-label="Number of questions" className="flex flex-wrap gap-2">
        {([...COUNTS, "all"] as (number | "all")[]).map((c) => (
          <button
            key={c}
            role="radio"
            aria-checked={count === c}
            onClick={() => setCount(c)}
            className={clsx(
              "rounded-lg border-2 px-4 py-2 text-sm font-semibold transition-colors",
              count === c ? "border-indigo-600 bg-indigo-600 text-white" : "border-slate-200 bg-white text-slate-800 hover:border-slate-300",
            )}
          >
            {c === "all" ? "All" : c}
          </button>
        ))}
      </div>
      </div>)}

      <Card className="mt-6 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-700" aria-live="polite">
          {chosen.length === 0
            ? "Pick at least one topic to start."
            : available === 0
              ? `These topics have no ${level === "any" ? "" : `${level} `}${qtype === "all" ? "" : `${qtype} answer `}questions yet. Try another level or kind.`
              : `${willAsk} question${willAsk === 1 ? "" : "s"} from ${chosen.length} topic${chosen.length === 1 ? "" : "s"}${level === "any" ? ", in random order" : `, ${level} only`}.`}
        </p>
        <Button onClick={start} loading={starting} disabled={chosen.length === 0 || available === 0}>Start practice</Button>
      </Card>
    </>
  );
}

/** Paste or upload a list of topics (for a test). It only suggests topics: the student can change them. */
function TopicList({
  subject, chapters, onSuggest,
}: { subject: string; chapters: Chapter[]; onSuggest: (keys: string[]) => void }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [fileName, setFileName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<TopicMatch | null>(null);
  const file = useRef<HTMLInputElement>(null);
  const [picked, setPicked] = useState<Set<string>>(new Set());

  async function readFile(f: File | undefined) {
    setError("");
    if (!f) return;
    const okType = /\.(txt|md|csv)$/i.test(f.name) || f.type.startsWith("text/");
    if (!okType) { setError("Please choose a plain text file (.txt). For a PDF or photo, type or paste the topics instead."); return; }
    if (f.size > 100_000) { setError("That file is too big for a topic list (the limit is 100 KB)."); return; }
    setText(await f.text());
    setFileName(f.name);
  }

  async function find() {
    setBusy(true);
    setError("");
    try {
      const r = await api.post<TopicMatch>("/topics/match", { subject, text });
      setResult(r);
      setPicked(new Set(r.matched.map((m) => m.key)));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't read that.");
    } finally {
      setBusy(false);
    }
  }

  function apply() {
    onSuggest([...picked]);
    setOpen(false);
  }

  const title = (key: string) => chapters.find((c) => c.key === key)?.title ?? key;

  return (
    <Card className="mb-4">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full items-center gap-2 text-left text-sm font-semibold text-slate-900"
      >
        <FileUp className="h-4 w-4 text-indigo-600" aria-hidden />
        I have a list of topics for a test
        <span className="ml-auto text-xs font-normal text-slate-500">{open ? "Hide" : "Show"}</span>
      </button>
      {open && (
        <div className="mt-3">
          <p className="text-sm text-slate-600">
            Paste the topics, or upload a text file. For example: <em>Fractions, Symmetry, chapters 7 to 9</em>.
            We match them to the topics below and you can change the choice before you start.
          </p>
          <textarea
            value={text}
            onChange={(e) => { setText(e.target.value); setFileName(""); }}
            rows={5}
            maxLength={20000}
            aria-label="Topics for the test"
            className="mt-3 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30"
            placeholder={"One topic per line, or separated by commas"}
          />
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <input ref={file} type="file" accept=".txt,.md,.csv,text/plain" className="hidden" onChange={(e) => readFile(e.target.files?.[0])} />
            <Button variant="secondary" onClick={() => file.current?.click()}>Upload a text file</Button>
            {fileName && <span className="text-xs text-slate-600">{fileName}</span>}
            <Button onClick={find} loading={busy} disabled={!text.trim()}>Find the topics</Button>
          </div>
          {error && <Alert tone="error" className="mt-3">{error}</Alert>}

          {result && (
            <div className="mt-4 space-y-3 text-sm">
              {result.matched.length > 0 ? (
                <div>
                  <p className="font-medium text-slate-900">Found {result.matched.length} topic{result.matched.length === 1 ? "" : "s"}. Untick any that are wrong:</p>
                  <ul className="mt-2 space-y-1">
                    {result.matched.map((m) => (
                      <li key={m.key}>
                        <label className="flex items-start gap-2">
                          <input
                            type="checkbox"
                            className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600"
                            checked={picked.has(m.key)}
                            onChange={() => setPicked((p) => { const n = new Set(p); if (n.has(m.key)) n.delete(m.key); else n.add(m.key); return n; })}
                          />
                          <span>
                            <span className="font-medium text-slate-900">Chapter {m.chapter_no}: {m.title}</span>
                            <span className="block text-xs text-slate-500">from {m.because.join(", ")}</span>
                          </span>
                        </label>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : (
                <Alert tone="warning">Nothing in your list matched this subject&apos;s topics. Try the topic names, or tick them below.</Alert>
              )}
              {result.ambiguous.length > 0 && (
                <Alert tone="info">
                  <p className="font-medium">Too general to choose for you:</p>
                  <ul className="mt-1 list-disc pl-5">
                    {result.ambiguous.map((a) => (
                      <li key={a.text}>“{a.text}” could be {a.candidates.map((c) => title(c.key)).join(", ")}</li>
                    ))}
                  </ul>
                </Alert>
              )}
              {result.not_found.length > 0 && (
                <p className="text-slate-600">
                  Not found in this subject: {result.not_found.map((n) => `“${n}”`).join(", ")}. Tick them yourself below if you know where they are.
                </p>
              )}
              <div className="flex gap-2">
                <Button onClick={apply} disabled={picked.size === 0}>Use these topics</Button>
                <Button variant="secondary" onClick={() => setResult(null)}>Clear</Button>
              </div>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
