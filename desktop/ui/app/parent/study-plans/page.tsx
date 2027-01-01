"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import clsx from "clsx";
import { CalendarPlus, FileUp, Pencil, Trash2 } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { dayLabel, isoDay } from "@/lib/format";
import type {
  Child, CalendarEvent, EventForm, EventKind, ImportPreview, MuteAction, ReminderState, SyllabusMatch, Topic,
} from "@/lib/types";
import { EventCard, KIND, MonthCalendar, UpcomingList, eventsOn } from "@/components/calendar";
import { PreparationToggle } from "@/components/preparation";
import { PracticeTestGenerator } from "@/components/practice-tests";
import { Alert, Badge, Button, Card, Loading, PageHeader, ResetSelections, SectionTitle } from "@/components/ui";

const input =
  "block w-full rounded-lg border bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30";

export default function StudyPlanParentPage() {
  const [children, setChildren] = useState<Child[] | null>(null);
  const [events, setEvents] = useState<CalendarEvent[] | null>(null);
  const [topics, setTopics] = useState<Topic[]>([]);
  const [who, setWho] = useState<string>("all"); // "all" or a child's id
  const [selected, setSelected] = useState(isoDay(new Date()));
  const [editing, setEditing] = useState<CalendarEvent | "new" | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [tab, setTab] = useState<"calendar" | "tests">("calendar");
  useEffect(() => {
    const fromHash = () => { if (window.location.hash === "#tests") setTab("tests"); };
    fromHash();
    window.addEventListener("hashchange", fromHash);
    return () => window.removeEventListener("hashchange", fromHash);
  }, []);
  function pickTab(t: "calendar" | "tests") { setTab(t); window.history.replaceState(null, "", t === "tests" ? "#tests" : window.location.pathname); }

  const reload = useCallback(async () => {
    try {
      const q = who === "all" ? "" : `?student_id=${who}`;
      setEvents(await api.get<CalendarEvent[]>(`/parent/calendar${q}`));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't load the calendar.");
    }
  }, [who]);

  useEffect(() => {
    Promise.all([api.get<Child[]>("/parent/children"), api.get<Topic[]>("/parent/topics")])
      .then(([c, t]) => { setChildren(c); setTopics(t); })
      .catch((e) => setError(e.message));
  }, []);
  useEffect(() => { reload(); }, [reload]);

  if (error && !events) return <Alert tone="error">{error}</Alert>;
  if (!children || !events) return <Loading />;

  const day = eventsOn(events, selected);

  return (
    <>
      <PageHeader
        title="Tests and calendar"
        description="The academic calendar, with exams and holidays, and practice tests made from the question bank."
      />
      <div role="tablist" aria-label="Study plan" className="mb-5 flex gap-2 border-b border-slate-200">
        {([["calendar", "Academic calendar"], ["tests", "Practice Test Generator"]] as const).map(([id, label]) => (
          <button key={id} role="tab" aria-selected={tab === id} onClick={() => pickTab(id)}
            className={clsx("-mb-px border-b-2 px-3 py-2 text-sm font-semibold", tab === id ? "border-indigo-600 text-indigo-700" : "border-transparent text-slate-600 hover:text-slate-900")}>
            {label}
          </button>
        ))}
      </div>
      {tab === "tests" ? (
        <PracticeTestGenerator children={children} />
      ) : children.length === 0 ? (
        <Alert tone="info">Add a child first (My family), then you can build their calendar here.</Alert>
      ) : (
        <>
          {notice && <Alert tone="success" className="mb-4">{notice}</Alert>}
          {error && <Alert tone="error" className="mb-4">{error}</Alert>}

          <div className="mb-4 flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-2 text-sm font-medium text-slate-700">
              Show
              <select value={who} onChange={(e) => { setWho(e.target.value); setEditing(null); }} className={clsx(input, "w-auto border-slate-300")}>
                <option value="all">Everyone&apos;s dates</option>
                {children.map((c) => <option key={c.id} value={c.id}>{c.first_name}&apos;s dates (and family holidays)</option>)}
              </select>
            </label>
            <Button onClick={() => { setEditing("new"); setNotice(""); }}><CalendarPlus className="h-4 w-4" aria-hidden /> Add to {dayLabel(selected)}</Button>
            <ResetSelections onReset={() => { setWho("all"); setSelected(isoDay(new Date())); setEditing(null); setNotice(""); }} />
          </div>

          <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
            <MonthCalendar events={events} selected={selected} onSelect={(d) => { setSelected(d); setEditing(null); }} />

            <aside aria-label={`Entries for ${dayLabel(selected)}`}>
              <h2 className="mb-2 text-sm font-semibold text-slate-900">{dayLabel(selected)}</h2>
              {editing ? (
                <EventEditor
                  key={editing === "new" ? `new-${selected}` : editing.id}
                  initial={editing === "new" ? null : editing}
                  date={selected} children={children} topics={topics}
                  defaultChild={who === "all" ? null : Number(who)}
                  onCancel={() => setEditing(null)}
                  onDone={async (message) => { setEditing(null); setNotice(message); await reload(); }}
                />
              ) : day.length === 0 ? (
                <p className="rounded-lg border border-dashed border-slate-300 p-4 text-sm text-slate-500">
                  Nothing on this day. Use “Add to {dayLabel(selected)}” to put in an exam, a holiday or another date.
                </p>
              ) : (
                <ul className="space-y-3">
                  {day.map((e) => (
                    <li key={e.id}>
                      <EventCard
                        e={e}
                        actions={<Button variant="secondary" onClick={() => setEditing(e)}><Pencil className="h-4 w-4" aria-hidden /> Edit or delete</Button>}
                      >
                        {e.reminders && <ReminderControls event={e} onChange={reload} />}
                        {e.kind === "exam" && <PreparationToggle eventId={e.id} parent />}
                      </EventCard>
                    </li>
                  ))}
                </ul>
              )}
            </aside>
          </div>

          <SectionTitle>Coming up</SectionTitle>
          <Card><UpcomingList events={events} onPick={(d) => { setSelected(d); setEditing(null); }} /></Card>

          <SectionTitle hint="From a spreadsheet saved as CSV">Upload a calendar</SectionTitle>
          <ImportPanel
            children={children} reload={reload}
            onDone={(n) => setNotice(`${n} entr${n === 1 ? "y" : "ies"} added to the calendar.`)}
          />

          <Alert tone="info" className="mt-8">
            <Badge tone="amber">Coming later</Badge>{" "}
            A day-by-day study plan built from the exam dates and what your child already knows is planned for Phase 3.
          </Alert>
        </>
      )}
    </>
  );
}

// ---- reminders on an exam ----------------------------------------------------------------------

function ReminderControls({ event, onChange }: { event: CalendarEvent; onChange: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const r = event.reminders as ReminderState;

  async function act(action: MuteAction) {
    setBusy(true);
    setError("");
    try {
      await api.post(`/parent/calendar/events/${event.id}/reminders`, { action });
      onChange();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't change that.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-3 rounded-lg bg-slate-50 p-2.5">
      <p className="text-xs font-medium text-slate-700">
        Reminders: {r.state === "on" ? "on" : r.state === "snoozed" ? `snoozed until ${dayLabel(r.snoozed_until!)}` : "off until the exam is over"}
      </p>
      <div className="mt-1.5 flex flex-wrap gap-1.5">
        {r.state !== "on" && <Button variant="secondary" disabled={busy} onClick={() => act("enable")}>Turn on</Button>}
        {r.state === "on" && (
          <>
            <Button variant="secondary" disabled={busy} onClick={() => act("snooze_1")}>Snooze 1 day</Button>
            <Button variant="secondary" disabled={busy} onClick={() => act("snooze_3")}>3 days</Button>
            <Button variant="secondary" disabled={busy} onClick={() => act("snooze_7")}>A week</Button>
            <Button variant="secondary" disabled={busy} onClick={() => act("disable")}>Turn off</Button>
          </>
        )}
      </div>
      {error && <p className="mt-1 text-xs text-rose-700">{error}</p>}
    </div>
  );
}

// ---- adding and editing ------------------------------------------------------------------------

function EventEditor({
  initial, date, children, topics, defaultChild, onCancel, onDone,
}: {
  initial: CalendarEvent | null; date: string; children: Child[]; topics: Topic[]; defaultChild: number | null;
  onCancel: () => void; onDone: (message: string) => void;
}) {
  const [f, setF] = useState<EventForm>(
    initial
      ? {
          kind: initial.kind, title: initial.title, start_date: initial.start_date, end_date: initial.end_date,
          student_id: initial.student_id, subject: initial.subject, chapter_keys: initial.chapters.map((c) => c.key),
          notes: initial.notes ?? "", syllabus_text: initial.syllabus_text ?? "", syllabus_unmatched: initial.syllabus_unmatched,
        }
      : {
          kind: "exam", title: "", start_date: date, end_date: date, student_id: defaultChild, subject: null,
          chapter_keys: [], notes: "", syllabus_text: "", syllabus_unmatched: [],
        },
  );
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState("");
  const [fields, setFields] = useState<Record<string, string>>({});

  const set = <K extends keyof EventForm>(k: K, v: EventForm[K]) => setF((x) => ({ ...x, [k]: v }));
  const gradesOfWho = useMemo(
    () => new Set((f.student_id === null ? children : children.filter((c) => c.id === f.student_id)).map((c) => c.grade)),
    [children, f.student_id],
  );
  const subjects = useMemo(() => {
    const m = new Map<string, string>();
    for (const t of topics) if (gradesOfWho.has(t.grade)) m.set(t.subject, t.subject_name);
    return [...m.entries()];
  }, [topics, gradesOfWho]);
  const chapters = topics.filter((t) => t.subject === f.subject && gradesOfWho.has(t.grade));

  async function save() {
    setBusy(true);
    setError("");
    setFields({});
    try {
      const exam = f.kind === "exam";
      const body = {
        ...f, end_date: f.end_date || f.start_date, subject: exam ? f.subject : null,
        chapter_keys: exam ? f.chapter_keys : [], syllabus_text: exam ? f.syllabus_text : "", syllabus_unmatched: exam ? f.syllabus_unmatched : [],
      };
      if (initial) await api.patch(`/parent/calendar/events/${initial.id}`, body);
      else await api.post("/parent/calendar/events", body);
      onDone(initial ? "Saved." : `${KIND[f.kind].label} added.`);
    } catch (e) {
      if (e instanceof ApiError) { setError(e.message); setFields(e.fields); }
      else setError("Couldn't save that.");
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    try {
      await api.delete(`/parent/calendar/events/${initial!.id}`);
      onDone("Removed from the calendar.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't remove that.");
      setBusy(false);
    }
  }

  const err = (k: string) => fields[k] && <p className="mt-1 text-xs text-rose-700">{fields[k]}</p>;

  return (
    <Card className="space-y-3">
      <h3 className="font-semibold text-slate-900">{initial ? "Edit this entry" : "New entry"}</h3>

      <fieldset>
        <legend className="mb-1 text-sm font-medium text-slate-800">What is it?</legend>
        <div className="flex flex-wrap gap-2" role="radiogroup">
          {(Object.keys(KIND) as EventKind[]).map((k) => (
            <button key={k} role="radio" aria-checked={f.kind === k} type="button" onClick={() => set("kind", k)}
              className={clsx("rounded-lg border-2 px-3 py-1.5 text-sm font-semibold",
                f.kind === k ? "border-indigo-600 bg-indigo-600 text-white" : "border-slate-200 bg-white text-slate-800 hover:border-slate-300")}>
              {KIND[k].label}
            </button>
          ))}
        </div>
        {err("kind")}
      </fieldset>

      <div>
        <label htmlFor="ev-title" className="mb-1 block text-sm font-medium text-slate-800">Name</label>
        <input id="ev-title" className={clsx(input, fields.title ? "border-rose-400" : "border-slate-300")} value={f.title} maxLength={120}
          onChange={(e) => set("title", e.target.value)}
          placeholder={f.kind === "exam" ? "Half-yearly Maths" : f.kind === "holiday" ? "Diwali break" : "Sports day"} />
        {err("title")}
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label htmlFor="ev-start" className="mb-1 block text-sm font-medium text-slate-800">First day</label>
          <input id="ev-start" type="date" className={clsx(input, fields.start_date ? "border-rose-400" : "border-slate-300")} value={f.start_date}
            onChange={(e) => setF((x) => ({ ...x, start_date: e.target.value, end_date: x.end_date < e.target.value ? e.target.value : x.end_date }))} />
          {err("start_date")}
        </div>
        <div>
          <label htmlFor="ev-end" className="mb-1 block text-sm font-medium text-slate-800">Last day</label>
          <input id="ev-end" type="date" min={f.start_date} className={clsx(input, fields.end_date ? "border-rose-400" : "border-slate-300")} value={f.end_date}
            onChange={(e) => set("end_date", e.target.value)} />
          {err("end_date")}
        </div>
      </div>

      <div>
        <label htmlFor="ev-who" className="mb-1 block text-sm font-medium text-slate-800">For</label>
        <select id="ev-who" className={clsx(input, "border-slate-300")} value={f.student_id ?? ""}
          onChange={(e) => setF((x) => ({ ...x, student_id: e.target.value ? Number(e.target.value) : null, subject: null, chapter_keys: [] }))}>
          <option value="">Every child</option>
          {children.map((c) => <option key={c.id} value={c.id}>{c.first_name} only</option>)}
        </select>
        {err("student_id")}
      </div>

      {f.kind === "exam" && (
        <>
          <div>
            <label htmlFor="ev-subject" className="mb-1 block text-sm font-medium text-slate-800">Subject <span className="font-normal text-slate-500">(optional)</span></label>
            <select id="ev-subject" className={clsx(input, "border-slate-300")} value={f.subject ?? ""}
              onChange={(e) => setF((x) => ({ ...x, subject: e.target.value || null, chapter_keys: [] }))}>
              <option value="">Not one subject</option>
              {subjects.map(([slug, name]) => <option key={slug} value={slug}>{name}</option>)}
            </select>
            {err("subject")}
          </div>
          <SyllabusBox
            form={f} topics={topics}
            onUse={(keys, text, unmatched) => setF((x) => ({ ...x, chapter_keys: keys, syllabus_text: text, syllabus_unmatched: unmatched }))}
          />
          {f.subject && (
            <fieldset>
              <legend className="mb-1 text-sm font-medium text-slate-800">Chapters it covers</legend>
              <p className="mb-1.5 text-xs text-slate-500">Tick them so we can tell whether practice so far is enough. With none ticked, the whole subject is used.</p>
              <div className="max-h-44 space-y-1 overflow-y-auto rounded-lg border border-slate-200 p-2">
                {chapters.map((c) => (
                  <label key={c.key} className="flex items-start gap-2 text-sm text-slate-800">
                    <input type="checkbox" className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600"
                      checked={f.chapter_keys.includes(c.key)}
                      onChange={() => set("chapter_keys", f.chapter_keys.includes(c.key) ? f.chapter_keys.filter((k) => k !== c.key) : [...f.chapter_keys, c.key])} />
                    <span>{c.chapter_no}. {c.title}</span>
                  </label>
                ))}
              </div>
              {err("chapter_keys")}
            </fieldset>
          )}
        </>
      )}

      <div>
        <label htmlFor="ev-notes" className="mb-1 block text-sm font-medium text-slate-800">Notes <span className="font-normal text-slate-500">(optional)</span></label>
        <textarea id="ev-notes" rows={2} maxLength={500} className={clsx(input, "border-slate-300")} value={f.notes} onChange={(e) => set("notes", e.target.value)} />
        {err("notes")}
      </div>

      {error && Object.keys(fields).length === 0 && <Alert tone="error">{error}</Alert>}
      {asking ? (
        <Alert tone="warning">
          <p>Remove “{initial!.title}” from the calendar? Its reminders stop too.</p>
          <div className="mt-2 flex gap-2">
            <Button variant="danger" onClick={remove} loading={busy}>Yes, remove it</Button>
            <Button variant="secondary" onClick={() => setAsking(false)} disabled={busy}>Keep it</Button>
          </div>
        </Alert>
      ) : (
        <div className="flex flex-wrap gap-2">
          <Button onClick={save} loading={busy}>{initial ? "Save" : "Add to calendar"}</Button>
          <Button variant="secondary" onClick={onCancel} disabled={busy}>Cancel</Button>
          {initial && <Button variant="ghost" onClick={() => setAsking(true)} disabled={busy} className="ml-auto !text-rose-700"><Trash2 className="h-4 w-4" aria-hidden /> Delete</Button>}
        </div>
      )}
    </Card>
  );
}

// ---- uploading a calendar -----------------------------------------------------------------------

const SAMPLE = `date,end_date,type,title,subject,notes
15/10/2026,23/10/2026,holiday,Diwali break,,
02/12/2026,,exam,Half-yearly Maths,Maths,Chapters 1 to 5`;

function ImportPanel({
  children, reload, onDone,
}: { children: Child[]; reload: () => Promise<void>; onDone: (n: number) => void }) {
  const [text, setText] = useState("");
  const [who, setWho] = useState("all");
  const [fileName, setFileName] = useState("");
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const file = useRef<HTMLInputElement>(null);

  async function readFile(f: File | undefined) {
    setError("");
    if (!f) return;
    if (!/\.(csv|txt|tsv)$/i.test(f.name) && !f.type.startsWith("text/")) {
      setError("Please choose a CSV file. In Excel or Google Sheets, use File, then Save as CSV. A PDF or photo can't be read yet.");
      return;
    }
    if (f.size > 100_000) { setError("That file is too big for a calendar (the limit is 100 KB)."); return; }
    setText(await f.text());
    setFileName(f.name);
    setPreview(null);
  }

  async function run(dry: boolean) {
    setBusy(true);
    setError("");
    try {
      const r = await api.post<ImportPreview>("/parent/calendar/import", {
        text, student_id: who === "all" ? null : Number(who), dry_run: dry,
      });
      if (dry) setPreview(r);
      else { setPreview(null); setText(""); setFileName(""); onDone(r.created); await reload(); }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't read that.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <p className="text-sm text-slate-600">
        Paste a calendar, or upload a CSV file (save a spreadsheet as CSV). The first row names the columns: <strong>date</strong>, <strong>type</strong> (exam, holiday or event)
        and <strong>title</strong> are needed; <strong>end_date</strong>, <strong>subject</strong> and <strong>notes</strong> are optional. Dates are day/month/year.
      </p>
      <pre className="mt-2 overflow-x-auto rounded-lg bg-slate-50 p-2 text-xs text-slate-700">{SAMPLE}</pre>
      <label htmlFor="import-who" className="mt-3 block text-sm font-medium text-slate-800">These dates are for</label>
      <select id="import-who" className={clsx(input, "mt-1 w-auto border-slate-300")} value={who} onChange={(e) => { setWho(e.target.value); setPreview(null); }}>
        <option value="all">Every child</option>
        {children.map((c) => <option key={c.id} value={c.id}>{c.first_name} only</option>)}
      </select>
      <textarea aria-label="Calendar as CSV" rows={5} maxLength={100000} value={text} onChange={(e) => { setText(e.target.value); setFileName(""); setPreview(null); }}
        className={clsx(input, "mt-3 border-slate-300 font-mono text-xs")} placeholder="Paste the calendar here" />
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <input ref={file} type="file" accept=".csv,.tsv,.txt,text/csv,text/plain" className="hidden" onChange={(e) => readFile(e.target.files?.[0])} />
        <Button variant="secondary" onClick={() => file.current?.click()}><FileUp className="h-4 w-4" aria-hidden /> Choose a file</Button>
        {fileName && <span className="text-xs text-slate-600">{fileName}</span>}
        <Button onClick={() => run(true)} loading={busy && !preview} disabled={!text.trim()}>Check it</Button>
      </div>
      {error && <Alert tone="error" className="mt-3">{error}</Alert>}

      {preview && (
        <div className="mt-4 text-sm">
          {preview.problems.length > 0 && (
            <Alert tone="warning" className="mb-3">
              <p className="font-medium">{preview.problems.length} row{preview.problems.length === 1 ? "" : "s"} can&apos;t be used:</p>
              <ul className="mt-1 list-disc pl-5">{preview.problems.map((p) => <li key={p.row}>Row {p.row}: {p.message}</li>)}</ul>
            </Alert>
          )}
          {preview.events.length > 0 ? (
            <>
              <p className="mb-1 font-medium text-slate-900">{preview.events.length} entr{preview.events.length === 1 ? "y" : "ies"} ready to add{preview.duplicates ? ` (${preview.duplicates} already in the calendar)` : ""}:</p>
              <ul className="max-h-56 divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200">
                {preview.events.map((e, i) => (
                  <li key={i} className="flex flex-wrap items-center gap-2 px-3 py-1.5">
                    <Badge tone={KIND[e.kind].tone}>{KIND[e.kind].label}</Badge>
                    <span className="font-medium text-slate-900">{e.title}</span>
                    <span className="text-slate-500">{dayLabel(e.start_date)}{e.end_date !== e.start_date ? ` to ${dayLabel(e.end_date)}` : ""}</span>
                  </li>
                ))}
              </ul>
              <Button className="mt-3" onClick={() => run(false)} loading={busy}>Add {preview.events.length} to the calendar</Button>
            </>
          ) : (
            <p className="text-slate-600">{preview.duplicates ? "Everything in this file is already in the calendar." : "Nothing in this file could be used."}</p>
          )}
        </div>
      )}
    </Card>
  );
}

// ---- an exam's syllabus ---------------------------------------------------------------------------

/** Paste or upload the syllabus; we suggest the chapters it names and the parent confirms. */
function SyllabusBox({
  form, topics, onUse,
}: {
  form: EventForm; topics: Topic[];
  onUse: (keys: string[], text: string, unmatched: string[]) => void;
}) {
  const [open, setOpen] = useState(Boolean(form.syllabus_text));
  const [text, setText] = useState(form.syllabus_text);
  const [fileName, setFileName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<SyllabusMatch | null>(null);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const file = useRef<HTMLInputElement>(null);

  async function readFile(f: File | undefined) {
    setError("");
    if (!f) return;
    if (f.size > 5 * 1024 * 1024) { setError("That file is too big for a syllabus (the limit is 5 MB)."); return; }
    setBusy(true);
    try {
      const body = new FormData();
      body.append("file", f);
      const r = await api.upload<{ text: string; kind: string; cut: boolean }>("/parent/calendar/syllabus/read", body);
      setText(r.text);
      setFileName(f.name + (r.cut ? " (only the first part was read)" : ""));
      setResult(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't read that file.");
    } finally {
      setBusy(false);
    }
  }

  async function find() {
    setBusy(true);
    setError("");
    try {
      const r = await api.post<SyllabusMatch>("/parent/calendar/syllabus/match", { text, subject: form.subject, student_id: form.student_id });
      setResult(r);
      setPicked(new Set(r.matched.map((m) => m.key)));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't read that.");
    } finally {
      setBusy(false);
    }
  }

  function use() {
    onUse([...picked], text, result?.not_found ?? form.syllabus_unmatched);
    setResult(null);
  }

  const label = (key: string) => topics.find((t) => t.key === key);

  return (
    <fieldset className="rounded-lg border border-slate-200 p-2.5">
      <legend className="px-1 text-sm font-medium text-slate-800">Syllabus</legend>
      {form.chapter_keys.length > 0 && !open && (
        <p className="text-xs text-slate-600">{form.chapter_keys.length} chapter{form.chapter_keys.length === 1 ? "" : "s"} chosen.</p>
      )}
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="text-sm font-medium text-indigo-700 hover:underline">
        {open ? "Hide the syllabus box" : form.syllabus_text ? "Change the syllabus" : "Add the syllabus (paste or upload)"}
      </button>
      {open && (
        <div className="mt-2">
          <p className="text-xs text-slate-500">
            Paste what the exam covers, or upload a text file or a PDF. Reminders then say which chapters are practised, which are left and which
            went badly. A photo or scanned PDF can&apos;t be read yet.
          </p>
          <textarea
            aria-label="Syllabus" rows={4} maxLength={20000} value={text}
            onChange={(e) => { setText(e.target.value); setFileName(""); setResult(null); }}
            className={clsx(input, "mt-2 border-slate-300")} placeholder={"One chapter or topic per line, or separated by commas\nFor example: Fractions, Symmetry, chapters 7 to 9"}
          />
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <input ref={file} type="file" accept=".txt,.md,.csv,.pdf,text/plain,application/pdf" className="hidden" onChange={(e) => { readFile(e.target.files?.[0]); e.target.value = ""; }} />
            <Button variant="secondary" onClick={() => file.current?.click()} disabled={busy}><FileUp className="h-4 w-4" aria-hidden /> Upload a file</Button>
            {fileName && <span className="text-xs text-slate-600">{fileName}</span>}
            <Button onClick={find} loading={busy} disabled={!text.trim()}>Find the chapters</Button>
          </div>
          {error && <Alert tone="error" className="mt-2">{error}</Alert>}
          {result && (
            <div className="mt-3 space-y-2 text-sm">
{result.needs_subject && <Alert tone="warning">That syllabus names only chapter numbers, which mean different chapters in each subject. Choose the subject first, then find the chapters again.</Alert>}
              {(result.subject_unclear?.length ?? 0) > 0 && <Alert tone="warning">That fits {result.subject_unclear!.map((u) => u.subject_name).join(" and ")} equally well, so no chapters were picked. Choose the subject, then find the chapters again.</Alert>}
              {result.subject_guess && result.matched.length > 0 && <p className="text-xs text-slate-600">No subject was chosen, so the subject was worked out from the words: {result.matched[0].subject_name}.</p>}
              {result.matched.length ? (
                <>
                  <p className="font-medium text-slate-900">Found {result.matched.length} chapter{result.matched.length === 1 ? "" : "s"}. Untick any that are wrong:</p>
                  <ul className="space-y-1">
                    {result.matched.map((m) => (
                      <li key={m.key}>
                        <label className="flex items-start gap-2">
                          <input type="checkbox" className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600" checked={picked.has(m.key)}
                            onChange={() => setPicked((p) => { const n = new Set(p); if (n.has(m.key)) n.delete(m.key); else n.add(m.key); return n; })} />
                          <span><span className="font-medium text-slate-900">{m.subject_name} {m.chapter_no}: {m.title}</span>
                            <span className="block text-xs text-slate-500">from {m.because.join(", ")}</span></span>
                        </label>
                      </li>
                    ))}
                  </ul>
                </>
              ) : !result.needs_subject && !(result.subject_unclear?.length) ? <Alert tone="warning">Nothing in the syllabus matched a chapter. Check the chapter names, or tick chapters below.</Alert> : null}
              {result.ambiguous.length > 0 && (
                <Alert tone="info">Too general to choose for you: {result.ambiguous.map((a) => `“${a.text}”`).join(", ")}. Tick the chapters yourself below.</Alert>
              )}
              {result.not_found.length > 0 && <p className="text-slate-600">Not found in the question bank: {result.not_found.map((n) => `“${n}”`).join(", ")}.</p>}
              <div className="flex gap-2">
                <Button onClick={use} disabled={picked.size === 0}>Use these chapters</Button>
                <Button variant="secondary" onClick={() => setResult(null)}>Clear</Button>
              </div>
            </div>
          )}
          {form.chapter_keys.length > 0 && !result && (
            <p className="mt-3 text-xs text-slate-600">
              Chosen: {form.chapter_keys.map((k) => { const t = label(k); return t ? `${t.subject_name} ${t.chapter_no}` : k; }).join(", ")}
              {form.syllabus_unmatched.length > 0 && <> · not found: {form.syllabus_unmatched.join("; ")}</>}
            </p>
          )}
        </div>
      )}
    </fieldset>
  );
}
