// ── Shared TypeScript types used by both apps/web and apps/api ──────

export type Grade = 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12;

export type Subject =
  | 'social-science'
  | 'science'
  | 'maths'
  | 'english'
  | 'hindi'
  | 'sanskrit';

export type QuestionType =
  | 'mcq'
  | 'short'
  | 'long'
  | 'true_false'
  | 'fill_blank'
  | 'match'
  | 'diagram'
  | 'source_based';

export type Difficulty = 'easy' | 'medium' | 'hard';

export type BloomLevel =
  | 'remember'
  | 'understand'
  | 'apply'
  | 'analyse'
  | 'evaluate'
  | 'create';

export type QuestionSource = 'curated' | 'ai_reviewed' | 'featured';

export type QuestionStatus =
  | 'curated'
  | 'pending_review'
  | 'ai_reviewed'
  | 'featured'
  | 'under_review'
  | 'retired';

export interface QuestionOption {
  key: string;    // 'A' | 'B' | 'C' | 'D'
  text: string;
}

export interface MarkingRubricPoint {
  point: string;
  marks: number;
}

export interface Question {
  id: string;
  grade: Grade;
  subject: Subject;
  chapter_no: number;
  chapter_title: string;
  sub_topic: string;
  type: QuestionType;
  difficulty: Difficulty;
  bloom_level: BloomLevel;
  stem: string;
  options?: QuestionOption[];
  correct_answer: string | string[];
  marking_rubric?: MarkingRubricPoint[];
  explanation: string;
  marks: number;
  source: QuestionSource;
  status?: QuestionStatus;
  ncert_ref?: string;
  tags?: string[];
  created_at: string;
  contributor?: string;
}

export type UserRole = 'student' | 'parent' | 'admin';

export interface User {
  id: string;
  email: string;
  name: string;
  role: UserRole;
  grade?: Grade;
  school_id?: string;
  parent_id?: string;   // for student accounts: FK to parent user
  bot_persona?: 'maa' | 'strict_teacher' | 'friendly_tutor';
  created_at: string;
}

export interface Attempt {
  id: string;
  student_id: string;
  question_id: string;
  session_id: string;
  student_answer: string;
  marks_awarded: number;
  max_marks: number;
  time_taken_s: number;
  ai_feedback?: string;
  attempted_at: string;
}

export interface MasteryScore {
  student_id: string;
  chapter_no: number;
  sub_topic: string;
  score_pct: number;        // 0–100
  attempts_count: number;
  last_updated: string;
}

export interface GeneratedPaper {
  id: string;
  created_by: string;
  grade: Grade;
  subject: Subject;
  chapters: number[];
  marks_config: Record<string, unknown>;
  question_ids: string[];
  docx_url?: string;
  pdf_url?: string;
  created_at: string;
}

export interface StudyPlan {
  id: string;
  student_id: string;
  exam_date: string;
  plan_json: StudyPlanDay[];
  generated_by_ai: boolean;
  created_at: string;
}

export interface StudyPlanDay {
  date: string;
  topic: string;
  chapter_no: number;
  reading_ref?: string;
  practice_q_count: number;
  mock_flag: boolean;
  notes?: string;
}

// Bot session types
export interface BotMessage {
  role: 'bot' | 'student';
  content: string;
  timestamp: string;
}

export interface BotSession {
  id: string;
  student_id: string;
  question_id: string;
  messages: BotMessage[];
  marks_awarded?: number;
  follow_up_count: number;
  completed: boolean;
  started_at: string;
  ended_at?: string;
}

// Answer sheet evaluation types
export interface SheetSubmission {
  id: string;
  student_id: string;
  paper_id?: string;
  status: 'processing' | 'ocr_done' | 'evaluated' | 'needs_review' | 'complete';
  total_marks_awarded?: number;
  total_marks_possible?: number;
  submitted_at: string;
}

export interface SheetPageOcr {
  id: string;
  submission_id: string;
  page_number: number;
  image_url: string;
  ocr_text?: string;
  ocr_confidence?: number;    // 0–1
  needs_human_review: boolean;
}

export interface SheetEvaluation {
  id: string;
  submission_id: string;
  question_id: string;
  detected_answer: string;
  marks_awarded: number;
  max_marks: number;
  ai_feedback: string;
  human_corrected: boolean;
  corrected_answer?: string;
}
