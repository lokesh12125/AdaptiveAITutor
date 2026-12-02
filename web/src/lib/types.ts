export type Role = "student" | "teacher" | "admin";
export type Difficulty = "easy" | "medium" | "hard";
export type Verdict =
  | "correct"
  | "partially_correct"
  | "incomplete"
  | "incorrect"
  | "irrelevant"
  | "generic"
  | "copied"
  | "invalid";

export interface User {
  id: string | null;
  username: string;
  display_name: string;
  role: Role;
  email?: string | null;
  anonymous?: boolean;
  is_active?: boolean;
  last_login_at?: string | null;
}

export interface Question {
  id: string;
  text: string;
  topic: string;
  difficulty: Difficulty;
  max_marks: number;
  is_practice: boolean;
  is_archived: boolean;
  created_at: string;
  attempts?: number;
  reference_answer?: string | null;
  reference_is_ai?: boolean;
  key_points?: string[];
  weights?: Record<string, number>;
  custom_weights?: boolean;
  notes?: string | null;
  my_attempt?: AttemptBrief | null;
}

export interface AttemptBrief {
  id: string;
  attempt_number: number;
  created_at: string;
  marks: number | null;
  max_marks: number;
  percentage: number | null;
  verdict: Verdict | null;
  needs_review: boolean;
  reviewed: boolean;
}

export interface AttemptListItem extends AttemptBrief {
  question_id: string;
  question: string;
  topic: string | null;
  difficulty: Difficulty | null;
  assignment_id: string | null;
  assignment_title: string | null;
  student_name: string | null;
}

export interface Assignment {
  id: string;
  title: string;
  description: string | null;
  due_at: string | null;
  is_published: boolean;
  allow_resubmission: boolean;
  reveal_model_answer: boolean;
  question_count: number;
  total_marks: number;
  created_at: string;
  published_at: string | null;
  is_overdue: boolean;
  answered?: number;
  submissions?: number;
  questions?: Question[];
}

export interface CriterionRow {
  key: string;
  label: string;
  weight: number;
  score: number;
  contribution: number;
}

export interface Breakdown {
  criteria: CriterionRow[];
  formula: string;
  raw_total: number;
  cap: { applied: boolean; limit: number | null; reason: string };
  total: number;
  max_marks: number;
  marks: number;
  marks_rounded: number;
  percentage: number;
  verdict: Verdict;
  verdict_label: string;
  verdict_reason: string;
  adjusted_by?: string;
}

export interface CriterionScore {
  key?: string;
  criterion: string;
  weight?: number;
  score: number;
  evidence: string;
  reason: string;
  evidence_status?: "verified" | "approximate" | "not_found" | "none" | "keywords";
  evidence_spans?: [number, number][];
  sample_scores?: number[];
}

export interface KeyPoint {
  point: string;
  status: "covered" | "partial" | "missing";
  evidence: string;
  evidence_spans?: [number, number][];
}

export interface Scores {
  final_score: number;
  grade: string;
  similarity_score: number;
  confidence_score: number;
  confidence_factors?: Record<string, number | null>;
  evaluation_method: string;
  model?: string | null;
  criteria_scores: CriterionScore[];
  verdict: Verdict;
  verdict_label: string;
  verdict_reason: string;
  breakdown: Breakdown;
  key_points: KeyPoint[];
  max_marks: number;
  marks: number;
}

export interface Feedback {
  summary: string;
  headline?: string;
  strengths: string[];
  weaknesses: string[];
  missing_points: string[];
  partial_points: string[];
  improvement_tips: string[];
  model_answer: string;
  practice_questions?: string[];
}

export interface Review {
  status: "pending" | "approved" | "overridden" | null;
  teacher_score: number | null;
  teacher_feedback: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
}

export interface Integrity {
  flags: { type: string; source: string; detail: string; matches?: string[] }[];
  manipulation_suspected: boolean;
  needs_review: boolean;
  review_reasons: string[];
}

/** Evaluation as stored (teacher view) or sanitised (student view). */
export interface Evaluation {
  id: string;
  final_score: number;
  grade: string;
  confidence_score: number;
  scores: Scores;
  feedback: Feedback;
  review: Review | null;
  needs_review: boolean;
  review_reasons?: string[];
  evaluation_method: string;
  created_at: string;
  // teacher-only
  question?: string;
  student_answer?: string;
  model_answer?: string;
  integrity?: Integrity;
  pipeline_trace?: { agent_name: string; agent_icon: string; status: string; duration_ms: number }[];
}

export interface AttemptDetail extends AttemptBrief {
  question: Question;
  assignment: { id: string; title: string } | null;
  answer: string;
  student: { id: string; name: string; username: string } | null;
  evaluation: Evaluation;
  flags?: Record<string, string>;
}

export interface RubricDefinition {
  criteria: { key: string; label: string; default_weight: number; description: string }[];
  verdicts: { key: Verdict; label: string; cap: number | null }[];
  formula: string;
}

export interface StudentProgress {
  answered: number;
  attempts: number;
  average: number | null;
  topics: { topic: string; average: number; answered: number }[];
  strongest: string | null;
  weakest: string | null;
  verdicts: Partial<Record<Verdict, number>>;
  recent: { created_at: string; percentage: number | null; verdict: Verdict | null; topic: string | null }[];
}

export interface TeacherOverview {
  students: number;
  questions: number;
  assignments: number;
  published: number;
  attempts: number;
  attempts_today: number;
  pending_reviews: number;
  average_percentage: number | null;
  verdicts: Partial<Record<Verdict, number>>;
  topics: { topic: string; average: number; answers: number }[];
}

export interface SubmissionGrid {
  assignment: Assignment;
  questions: { id: string; text: string; topic: string; max_marks: number }[];
  rows: {
    student: { id: string; name: string; username: string | null };
    cells: (AttemptBrief | null)[];
    total: number;
    max_total: number;
    percentage: number;
    needs_review: number;
  }[];
}

export interface ExamSummary {
  id: string;
  title: string;
  subject: string | null;
  description: string | null;
  collection: string | null;
  created_at: string;
  question_count?: number;
  total_marks: number;
  submission_count?: number;
  questions?: { id: string; number: number; label: string; question: string; model_answer: string; rubric: string | null; max_marks: number }[];
}

export interface Job {
  id: string;
  kind: string;
  label: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  progress: { done: number; total: number; percent: number };
  error: string | null;
  cancel_requested: boolean;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  result?: unknown;
}

export interface ExamSubmission {
  id: string;
  student: { id: string; name: string; roll_number: string | null } | null;
  created_at: string;
  source: string;
  filename: string | null;
  answers: { status: string; marks: number; needs_review: boolean }[];
  total_marks: number;
  max_total: number;
  percentage: number;
  grade: string;
  needs_review_count: number;
  unanswered_count: number;
}
