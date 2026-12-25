// The shapes the Python app sends. Kept in one place so a change to the API shows up as a type error.

export interface Parent {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  pending_email: string | null;
}

export interface Child {
  id: number;
  first_name: string;
  last_name: string;
  username: string | null;
  has_password: boolean;
  school: string;
  board: string;
  board_name: string;
  grade: number;
  section: string | null;
  date_of_birth: string | null;
}

export interface ChildSummary extends Child {
  answers: number;
  days_practised: number;
  last_practised: string | null;
  latest_round: { round_id: number; chapter_title: string; percent: number; finished_at: string } | null;
}

export interface Admin {
  id: number;
  email: string;
  name: string;
}

export type Me =
  | { role: "parent"; profile: Parent }
  | { role: "child"; profile: Child }
  | { role: "admin"; profile: Admin };

export type SourceStatus = "text_ready" | "needs_ocr" | "unreadable" | "link_saved";

export interface Source {
  id: number;
  kind: "textbook" | "question_paper" | "worksheet" | "notes" | "link";
  kind_name: string;
  title: string;
  grade: number | null;
  subject: string | null;
  subject_name: string | null;
  chapter_no: number | null;
  file_name: string | null;
  bytes: number | null;
  url: string | null;
  pages: number | null;
  text_chars: number | null;
  status: SourceStatus;
  notes: string | null;
  created_at: string;
}

export interface AdminSummary {
  reports: { open: number };
  review: { drafts: number; pending: number; approved: number; rejected: number; approved_in_bulk: number };
  library: { total: number; needs_ocr: number; by_kind: Record<string, number> };
}

export interface Chapter {
  pending_count?: number;
  key: string;
  grade: number;
  subject: string;
  subject_name: string;
  chapter_no: number;
  title: string;
  practice_count: number;
  later_count: number;
  by_difficulty?: Record<Difficulty, number>; // only from /chapters
}

export type Difficulty = "easy" | "medium" | "hard";
export type DifficultyChoice = "any" | Difficulty;

/** What a student can mark a question with. "incorrect" comes with a written report. */
export type Mark = "important" | "revisit" | "favourite" | "dont_know" | "out_of_syllabus" | "incorrect";

export interface TopicMatch {
  matched: { key: string; chapter_no: number; title: string; because: string[] }[];
  ambiguous: { text: string; candidates: { key: string; chapter_no: number; title: string }[] }[];
  not_found: string[];
}

export interface Report {
  id: number;
  kind: "incorrect" | "out_of_syllabus";
  text: string;
  status: "open" | "resolved";
  created_at: string;
  resolved_at: string | null;
  owner_note: string | null;
  reporter: { first_name: string; grade: number } | null;
  open_for_question: number;
  changed_since: boolean;
  question: {
    id: string; stem: string; options: Option[]; correct_answer: string; explanation: string;
    sub_topic: string; difficulty: string; subject_name: string; chapter_no: number;
    chapter_title: string | null; chapter_key: string | null;
  } | null;
}

export interface ReviewChapter extends Chapter {
  approved_in_bulk: number;
  pending_count: number;
  drafts: number;
  pending: number;
  approved: number;
  rejected: number;
}

export interface ReviewOverview {
  approved_in_bulk_total: number;
  pending_total: number;
  chapters: ReviewChapter[];
}

export interface DraftQuestion {
  id: string;
  type: string;
  stem: string;
  options: Option[];
  correct_answer: string;
  explanation: string;
  sub_topic: string;
  difficulty: string;
  status: "pending" | "approved" | "rejected";
  approved_in_bulk: boolean;
  changed_since_approved: boolean;
}

export interface Option {
  key: string;
  text: string;
}

export interface Question {
  id: string;
  type: string;
  stem: string;
  options: Option[];
  sub_topic: string;
  difficulty: string;
  marks: number;
}

export type RoundKind = "chapter" | "retry_wrong" | "custom";

export interface RoundStart {
  round_id: number;
  kind: RoundKind;
  chapter: Chapter | null;
  questions: Question[];
}

export interface AnswerResult {
  is_correct: boolean;
  correct_answer: string;
  explanation: string;
}

export interface ResultItem extends Question {
  my_marks: Mark[]; // the student's emoji marks (marks, from Question, is the points it is worth)
  chosen: string | null;
  is_correct: boolean | null;
  correct_answer: string;
  explanation: string;
}

export interface RoundResults {
  round_id: number;
  chapter: Partial<Chapter> & {
    key: string; title: string;
    chapters?: string[]; difficulty?: DifficultyChoice; count?: number | null; // a round over several topics
  };
  kind: RoundKind;
  started_at: string;
  finished_at: string | null;
  total: number;
  answered: number;
  correct: number;
  percent: number;
  to_retry: number;
  items: ResultItem[];
  child?: Child; // present when a parent is looking
}

export interface TopicScore {
  sub_topic: string;
  total: number;
  seen: number;
  right: number;
}

export interface ChapterProgress extends Chapter {
  rounds: number;
  best_percent: number | null;
  latest_percent: number | null;
  latest_round_id: number | null;
  mastered: number;
  seen: number;
  weak_sub_topics: { sub_topic: string; right: number; seen: number }[];
  topics: TopicScore[];
}

export interface HistoryItem {
  round_id: number;
  finished_at: string;
  kind: RoundKind;
  chapter_key: string;
  chapter_title: string;
  subject: string | null;
  correct: number;
  total: number;
  percent: number;
}

export interface SubjectSummary {
  subject: string;
  subject_name: string;
  topics: number;
  practice_count: number;
  seen: number;
  mastered: number;
  answers: number;
}

export interface Progress {
  subject: string | null; // the subject this view is limited to, or null for everything
  subjects: SubjectSummary[]; // always every subject, so a page can offer tabs
  days_practised: number;
  answers: number;
  chapters: ChapterProgress[];
  history: HistoryItem[];
  activity: { date: string; answers: number }[];
}

export interface ChildProgress extends Progress {
  child: Child;
}

export interface Health {
  ok: boolean;
  chapters: number;
  questions: number;
  problems: string[];
  email_configured: boolean;
}

export interface BackupFile {
  name: string;
  bytes: number;
}

// ---- the academic calendar (part of the Study plan), alerts and reminders ----------------------

export type EventKind = "exam" | "holiday" | "event";
export type MuteAction = "snooze_1" | "snooze_3" | "snooze_7" | "disable" | "enable";

export interface ReminderState {
  state: "on" | "snoozed" | "off";
  snoozed_until: string | null;
}

export interface CalendarEvent {
  id: number;
  kind: EventKind;
  kind_name: string;
  title: string;
  start_date: string; // 2026-03-05
  end_date: string;
  student_id: number | null; // null: every child
  child_name: string | null;
  subject: string | null;
  subject_name: string | null;
  chapters: { key: string; chapter_no: number; title: string }[];
  notes: string | null;
  reminders?: ReminderState; // exams, in the parent's view only
}

export interface EventForm {
  kind: EventKind;
  title: string;
  start_date: string;
  end_date: string;
  student_id: number | null;
  subject: string | null;
  chapter_keys: string[];
  notes: string;
}

export interface Topic {
  key: string;
  grade: number;
  subject: string;
  subject_name: string;
  chapter_no: number;
  title: string;
}

export interface ImportPreview {
  events: { kind: EventKind; title: string; start_date: string; end_date: string; subject: string | null; notes: string | null }[];
  problems: { row: number; message: string }[];
  duplicates: number;
  created: number;
}

export interface AlertItem {
  id: number;
  kind: "exam_soon" | "low_preparation" | "no_practice";
  title: string;
  body: string;
  read: boolean;
  created_at: string;
  event_id: number;
  event_title: string;
  event_start: string;
  child_name: string;
}

export interface NotifySettings {
  phone: string | null;
  notify_email: boolean;
  notify_whatsapp: boolean;
  email_configured: boolean;
  whatsapp_configured: boolean;
  public_url: string;
  links_only_work_on_this_computer: boolean;
}

export interface LinkInfo extends ReminderState {
  title: string;
  start_date: string;
  end_date: string;
  subject_name: string | null;
  children: string[];
  expired: boolean;
}
