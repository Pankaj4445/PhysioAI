export type Role = "DOCTOR" | "PATIENT" | "ADMIN";
export type Profile = Record<string, unknown>;
export type User = {
  id: string;
  email: string;
  name: string;
  role: Role;
  profile: Profile;
};
export type Doctor = {
  id: string;
  name: string;
  profile: {
    specialization: string;
    clinic: string;
    bio: string;
    duration: number;
  };
};
export type Appointment = {
  created_at: string;
  proposed_start: string | null;
  proposal_by: string | null;
  id: string;
  doctor_id: string;
  patient_id: string;
  starts_at: string;
  ends_at: string;
  status: "PENDING" | "CONFIRMED" | "COMPLETED" | "CANCELLED" | "RESCHEDULED";
  mode: "IN_PERSON" | "TELE_REHAB";
  participant: string | null;
};
export type Exercise = {
  id: string;
  name: string;
  instructions: string;
  has_video: boolean;
};
export type Video = {
  media_path?: string;
  id: string;
  status: "QUEUED" | "PROCESSING" | "COMPLETED" | "FAILED";
  metadata: { description: string } | null;
};
export type Prescription = {
  exercise_id: string;
  sets: number;
  reps: number;
  hold_seconds: number;
  frequency: string;
  difficulty: "GENTLE" | "MODERATE" | "CHALLENGING";
  sessions_per_week: number;
};
export type Plan = {
  id: string;
  doctor_id: string;
  active: boolean;
  created_at: string;
  diagnosis: string;
  goals: string;
  weeks: number;
  precautions: string;
  exercises: (Prescription &
    Pick<Exercise, "name" | "instructions"> & { video: Video | null })[];
};
export type ProgressEntry = {
  mobility?: number | null;
  day: string;
  completed_exercises: string[];
  pain: number;
  rom: number | null;
  fatigue: number;
  stiffness: number;
  notes: string;
};
export type Progress = {
  scheduled_exercises: string[];
  entries: ProgressEntry[];
  streak: number;
  pain_delta: number | null;
  weekly: { week: string; sessions: number; completion_rate: number | null }[];
};
export type KnowledgeEntry = {
  id: string;
  doctor_id: string;
  created_at: string;
  version: number;
  status: string;
  archived: boolean;
  entry_type: "CONDITION" | "EXERCISE" | "CASE" | "RULE";
  title: string;
  region: string;
  symptoms: string;
  protocol: string;
  red_flags: string;
  severity: "LOW" | "MODERATE" | "HIGH";
  notes: string;
  reference: string | null;
};
export type Citation = {
  number: number;
  title: string;
  source: string | null;
  category: string;
  author_doctor_id: string | null;
};
export type Message = {
  role: "user" | "assistant";
  body: string;
  citations: Citation[];
  urgent?: boolean;
};
export type Conversation = {
  id: string;
  patient_id: string;
  created_at: string;
};
