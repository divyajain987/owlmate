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
  exam_year: number | null;
  exam_name: string | null;
  school: string | null;
  total_marks: number | null;
  has_answer_key: boolean | null;
  /** The uploader asked for a practice test layout to be made from this paper, and what was read from it (null while waiting). */
  make_layout: boolean;
  layout: { total_marks: number; questions: number } | null;
  via: "upload" | "camera";
  capture_batch: string | null;
  page_no: number | null;
  parent_id: number | null;
  from_parent: string | null; // who shared it, when a parent did
  knowledge?: KbJob | null; // the latest "Add to knowledge base" job that covered this item
}

export interface KbJob {
  id: number;
  source_id: number;
  source_ids: number[];
  mode: "extract" | "material";
  status: "queued" | "running" | "done" | "failed";
  step: string | null;
  grade: number | null;
  subject: string | null;
  pages_sent: number | null;
  model: string | null;
  prompt_version: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  found: number;
  error: string | null;
  profile: {
    title: string; language: string; total_marks: number | null; duration_minutes: number | null; has_answer_key: boolean;
    marking_notes: string; difficulty_overview: string;
    sections: { name: string; question_type: string; count: number | null; marks_each: number | null; instructions: string }[];
  } | null;
  created_at: string;
  finished_at: string | null;
  counts: { pending: number; approved: number; rejected: number };
}

export interface KbCandidate {
  id: number;
  job_id: number;
  source_id: number;
  status: "pending" | "approved" | "rejected";
  number: string | null;
  page: number | null;
  qtype: string;
  stem: string;
  options: { key: string; text: string }[];
  answer: string | null;
  rubric: { point: string; marks: number }[];
  answer_from_paper: boolean;
  explanation: string;
  marks: number | null;
  difficulty: "easy" | "medium" | "hard";
  difficulty_reason: string;
  bloom_level: string;
  chapter_no: number | null;
  sub_topic: string;
  needs_figure: boolean;
  confidence: number;
  edited: boolean;
  question_id: string | null;
  problem: string | null; // why it can't be approved yet, or null when it can
}

export interface KbGroup {
  job: KbJob;
  source_title: string;
  grade: number;
  subject: string;
  subject_name: string;
  chapters: { no: number; title: string }[];
  candidates: KbCandidate[];
}

export interface AdminSummary {
  reports: { open: number };
  feedback: { new: number };
  review: { drafts: number; pending: number; approved: number; rejected: number; approved_in_bulk: number };
  library: { total: number; needs_ocr: number; by_kind: Record<string, number>; access_requests: number };
}

export type AccessStatus = "requested" | "approved" | "denied" | "revoked" | "withdrawn";

export interface ConsentWording {
  version: string;
  title: string;
  paragraphs: string[];
  checks: { id: string; text: string }[];
}

/** A parent's view of their own permission to share papers. */
export interface LibraryAccess {
  status: AccessStatus | null;
  consent: ConsentWording;
  consent_current: boolean;
  consented_at: string | null;
  agreed_version: string | null;
  decided_at: string | null;
  owner_note: string | null;
  can_request: boolean;
  can_upload: boolean;
  uploads: number;
  kinds: { value: string; label: string }[];
}

/** The owner's view of one parent's request. */
export interface AccessRequest {
  parent_id: number;
  name: string;
  email: string;
  children: number;
  uploads: number;
  status: AccessStatus;
  consent_version: string;
  consent_current: boolean;
  consent_text: string;
  consented_at: string;
  requested_at: string;
  decided_at: string | null;
  owner_note: string | null;
  history: { event: string; consent_version: string | null; note: string | null; at: string }[];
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
  counts?: Record<Difficulty, Record<QGroup, number>>; // only from /chapters: how many of each kind at each level
}

/** objective = multiple choice and true/false; short = short answer (and fill in the blank); long = long answer */
export type QGroup = "objective" | "short" | "long";
export type QtypeChoice = "all" | QGroup;

export type Difficulty = "easy" | "medium" | "hard";
export type DifficultyChoice = "any" | Difficulty;

/** What a student can mark a question with. "incorrect" comes with a written report. */
export type Mark = "important" | "revisit" | "favourite" | "dont_know" | "out_of_syllabus" | "incorrect";

export interface TopicMatch {
  matched: { key: string; chapter_no: number; title: string; because: string[] }[];
  ambiguous: { text: string; candidates: { key: string; chapter_no: number; title: string }[] }[];
  not_found: string[];
}

export interface ReportContext {
  student: { first_name: string; last_name: string; grade: number; section: string | null; school: string; board: string; board_name: string };
  question: { id: string; subject: string; subject_name: string; chapter_no: number; chapter_title: string | null; sub_topic: string; difficulty: string; type: string };
  practice: {
    round_id: number; kind: string; difficulty_selected: string; count_selected: number | null; topics_selected: string[];
    answer_given: string | null; answer_was_right: boolean | null;
  } | null;
  exams: { title: string; start_date: string; syllabus: string | null }[];
}

export interface NoticeItem {
  id: number;
  kind: "report_received" | "report_sent" | "report_decided" | "treat_asked" | "test_assigned" | "test_due_soon" | "test_overdue" | "test_done";
  title: string;
  body: string;
  report_id: number | null;
  assignment_id?: number | null;
  created_at: string;
  read: boolean;
}

export interface Report {
  id: number;
  kind: "incorrect" | "out_of_syllabus";
  text: string;
  status: "open" | "resolved";
  decision: "accepted" | "rejected" | null;
  action: string | null;
  context: ReportContext | null;
  withheld: boolean;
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
  rewards?: RewardEarned;
}

export interface MarkingPoint { point: string; marks: number }

/** What a student sees after writing an answer: the model answer and the marking points. */
export interface WrittenReveal {
  model_answer: string; marking_rubric: MarkingPoint[]; explanation: string; marks: number;
  /** True when the app marked the answer against the answer key (the default); false when the student has to mark it. */
  auto?: boolean; is_correct?: boolean; awarded?: number; rewards?: RewardEarned; confidence?: "high" | "rough";
  matched?: string[]; missed?: string[];
}
export interface WrittenMarked extends WrittenReveal { is_correct: boolean; awarded: number; rewards?: RewardEarned }

export interface ResultItem extends Question {
  my_marks: Mark[]; // the student's emoji marks (marks, from Question, is the points it is worth)
  chosen: string | null;
  is_correct: boolean | null;
  correct_answer: string; // for a written question, the model answer
  explanation: string;
  marking_rubric?: MarkingPoint[] | null;
  written?: { text: string; awarded: number | null; marks: number } | null;
}

export interface RoundResults {
  round_id: number;
  chapter: Partial<Chapter> & {
    key: string; title: string;
    chapters?: string[]; difficulty?: DifficultyChoice; qtype?: QtypeChoice; count?: number | null; // a round over several topics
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
  syllabus_text: string | null;
  syllabus_unmatched: string[]; // lines of the syllabus that matched no chapter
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
  syllabus_text: string;
  syllabus_unmatched: string[];
}

export interface SyllabusMatch {
  matched: { key: string; chapter_no: number; title: string; subject: string; subject_name: string; because: string[] }[];
  ambiguous: { text: string; candidates: { key: string; chapter_no: number; title: string }[] }[];
  not_found: string[];
  subject_guess?: string | null;            // the subject it looks like, when none was chosen
  subject_unclear?: { subject: string; subject_name: string }[]; // two subjects fit equally (Hindi and Sanskrit): choose one
  needs_subject?: boolean;                  // it names only chapter numbers, which mean nothing without a subject
}

export type ChapterStatus = "not_started" | "weak" | "in_progress" | "covered";

export interface Preparation {
  student_id: number;
  first_name: string;
  days_left: number;
  measured: boolean;
  total?: number;
  seen?: number;
  right?: number;
  coverage?: number;
  accuracy?: number;
  wanted_coverage?: number;
  ready?: boolean;
  chapters?: { key: string; chapter_no: number; title: string; subject_name: string; total: number; seen: number; right: number; status: ChapterStatus }[];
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
  chapter_keys?: string[];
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

// ---- rewards ------------------------------------------------------------------------------------

export interface RewardBadge { id: string; name: string; emoji: string; text: string; earned_at: string | null }
export interface RewardTreat { id: number; title: string; cost: number; active: boolean; student_id: number | null; for?: string | null; can_afford?: boolean; asked?: boolean }
export interface RewardClaim {
  id: number; title: string; cost: number; status: "requested" | "given" | "declined" | "cancelled";
  note: string | null; created_at: string; decided_at: string | null; student_id: number; child?: string;
}
export interface RewardLevel { number: number; name: string; emoji: string; from: number; next_name: string | null; next_at: number | null; percent: number }
export interface RewardStreak { current: number; best: number; practised_today: boolean; start: string }
export interface RewardSummary {
  balance: number; available: number; lifetime: number; reserved: number;
  level: RewardLevel; streak: RewardStreak; today: { stars: number; cap: number };
  badges: RewardBadge[];
  recent: { kind: string; label: string; points: number; day: string; detail: string | null }[];
  how: { tiers: { percent: number; stars: number }[]; min_questions: number; cap: number; streaks: { days: number; bonus: number }[]; badge: number; report: number };
  treats: RewardTreat[]; claims: RewardClaim[];
  /** Short goals that are close: the next star, streak bonus, badge or treat. */
  quick_wins?: { emoji: string; text: string }[];
}
/** What one answer or a finished round just earned. */
export interface RewardEarned {
  points: number; stars?: number; percent?: number; counted?: boolean; why?: "retry" | "short" | "cap" | null;
  badges: { id: string; name: string; emoji: string; text: string }[]; streak_bonus?: number;
}
export interface ParentRewards {
  children: { id: number; first_name: string; available: number; balance: number; level: RewardLevel; streak: RewardStreak }[];
  treats: RewardTreat[];
  requests: RewardClaim[];
}

// ---- the paper generator ------------------------------------------------------------------------

export interface PaperBank {
  student: { id: number; first_name: string; grade: number; board: string; board_name: string; school: string };
  subjects: {
    subject: string; name: string; chapters: { key: string; chapter_no: number; title: string; counts: Record<QGroup, number>; total: number }[];
    section_kinds: { kind: SectionKind; title: string }[]; writing_topics: { key: string; label: string }[];
  }[];
}
/** bank = questions from the question bank (objective, short or long); the rest are library tasks, or the parent's own. */
export type SectionKind = "bank" | "passage" | "writing" | "map" | "diagram" | "own";
export interface PaperQuestion {
  id: string; number: number; type: string; stem: string; options: { key: string; text: string }[]; marks: number;
  difficulty: string; chapter_no: number; sub_topic: string; answer: string; rubric: { point: string; marks: number }[]; explanation: string;
}
export interface Paper {
  id: number; title: string; subject: string; subject_name: string; grade: number; board_name: string; school: string | null;
  exam_name: string | null; duration: string | null; total_marks: number; question_count: number; warnings: string[];
  created_at: string; for: string | null; student_id: number;
  /** The exam-style layout this paper was made from, and how alike its split of marks is (0 to 100). */
  layout?: { id: string; name: string; total_marks: number; similarity: number };
  sections: { name: string; group: QGroup; title: string; marks: number; questions: PaperQuestion[] }[];
}
export interface Assignment {
  id: number; paper_id: number; title: string; student_id: number; child: string; subject_name: string; total_marks: number;
  due_at: string; due_label: string; note: string | null; status: "assigned" | "done" | "cancelled"; overdue: boolean; done_at: string | null; assigned_at: string;
  submission: "submitted" | "marked" | null; awarded: number | null;
}
export interface SubmissionInfo {
  id: number; status: "submitted" | "marked"; submitted_by: "child" | "parent"; submitted_at: string; marked_at: string | null;
  total_awarded: number | null; total_marks: number; answer_files: number; note: string | null;
}
export interface TestTopicScore { sub_topic: string; awarded: number; max_marks: number; percent: number }
export interface TestResult {
  assignment_id: number; title: string; total_awarded: number; total_marks: number; percent: number; marked_at: string | null;
  questions: { question_id: string; number: number; section: string; max_marks: number; awarded: number | null; sub_topic: string }[];
  weak: TestTopicScore[]; strong: TestTopicScore[];
}
export interface MarkingQuestion {
  id: string; number: number; section: string; stem: string; type: string; marks: number; answer: string; rubric: unknown[];
  options: { key: string; text: string }[]; awarded: number | null; sub_topic: string; in_bank: boolean; chapter_key: string | null;
}
export interface SubmissionFile { id: number; kind: "answers" | "marked"; file_name: string; mime: string; bytes: number; learn_ok: boolean; uploaded_at: string }
export interface MarkingData {
  assignment_id: number; title: string; child: string; total_marks: number; submission: SubmissionInfo | null; files: SubmissionFile[];
  chapters: { key: string; label: string }[];
  questions: MarkingQuestion[]; result: TestResult | null;
}
export interface PaperRow { id: number; title: string; subject_name: string; total_marks: number; created_at: string; for: string; questions: number }

export interface PaperLayoutSection {
  kind: SectionKind; group: QGroup | null; title: string; count: number; marks_each: number; themes: string[]; chapters: number[]; topic: string;
}
/** An exam-style layout: the cyclic test (25 marks) or the term / semester exam (80 marks). */
export interface PaperLayout {
  id: string; subject: string; kind: "cyclic" | "term"; name: string; total_marks: number; marks: number; duration: string;
  exam_name: string; mix: { easy: number; medium: number; hard: number }; instructions: string[]; sections: PaperLayoutSection[];
}

/** Feedback about the app itself, from a parent or a child. */
export interface FeedbackItem {
  id: number; kind: "problem" | "idea" | "question" | "praise" | "content"; kind_name: string; text: string;
  status: "new" | "seen" | "done"; reply: string | null; created_at: string;
}
export interface AdminFeedbackItem extends FeedbackItem {
  page: string | null; device: string | null; author_role: "parent" | "child"; parent_name: string | null; parent_email: string | null;
  child: { name: string; grade: number; school: string | null; board: string } | null;
}

