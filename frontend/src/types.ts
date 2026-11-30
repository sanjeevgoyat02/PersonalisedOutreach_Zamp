// Mirrors backend/app/models.py + the run `state` dict. Keep in sync when the backend changes.

export type RunStatus =
  | "queued"
  | "running"
  | "needs_input"
  | "awaiting_review"
  | "do_not_send"
  | "approved"
  | "rejected"
  | "failed";

export type StageStatus = "running" | "ok" | "warn" | "needs_input" | "stop" | "failed";

export interface Prospect {
  full_name: string;
  company: string;
  title?: string | null;
  company_domain?: string | null;
  linkedin_url?: string | null;
  rep_notes?: string | null;
  channel?: "email" | "linkedin";
}

export interface Flag {
  code: string;
  severity: "info" | "warn" | "block";
  message: string;
  stage?: string | null;
}

export interface Candidate {
  id: string;
  full_name: string;
  title?: string | null;
  company: string;
  company_domain?: string | null;
  location?: string | null;
  evidence: string;
  source_url?: string | null;
  confidence: number;
}

export interface Signal {
  id: string;
  type: string;
  level: "person" | "company" | "industry";
  summary: string;
  evidence_quote?: string | null;
  source_url: string;
  source_title?: string | null;
  published_date?: string | null;
  grounded: boolean;
  recency: number;
  relevance: number;
  specificity: number;
  credibility: number;
  sensitivity: "none" | "caution" | "avoid";
  stale: boolean;
  score: number;
  eligible: boolean;
  rationale?: string | null;
  exclusion_reason?: string | null;
}

export interface Hook {
  signal_ids: string[];
  angle: string;
  why_it_matters: string;
  bridge_to_offer: string;
  personalisation_level: "person" | "company" | "role";
  confidence: number;
}

export interface Draft {
  subject_lines: string[];
  body: string;
  claims: { text: string; signal_id: string | null }[];
  rep_notes?: string | null;
  word_count: number;
}

export interface QACheck {
  name: string;
  passed: boolean;
  severity: "info" | "warn" | "block";
  detail: string;
}

export interface StageRecord {
  status: StageStatus;
  started_at: string;
  summary: string | null;
  duration_ms: number | null;
  output?: Record<string, unknown> | null;
}

export interface RunState {
  target?: Record<string, string | number | null>;
  flags: Flag[];
  stages: Record<string, StageRecord>;
  resolution?: { status: string; candidates: Candidate[]; notes?: string | null };
  role_change?: Record<string, string | null>;
  scored_signals?: Signal[];
  hook_choice?: { primary: Hook; alternatives: Hook[] };
  draft?: Draft;
  qa?: { passed: boolean; checks: QACheck[]; revisions: number };
  review?: { action: string; final_subject: string; final_body: string; edited: boolean; note?: string };
  usage?: { input_tokens: number; output_tokens: number; web_searches: number; cost_usd: number };
  sources?: { url: string; title?: string | null; page_age?: string | null }[];
}

export interface Run {
  id: string;
  created_at: string;
  status: RunStatus;
  mode: string; // LLM provider that ran it (gemini | anthropic)
  prospect: Prospect;
  state: RunState;
  current_stage: string | null;
  error: string | null;
  duration_ms: number | null;
}

export interface RunSummary {
  id: string;
  created_at: string;
  status: RunStatus;
  mode: string;
  prospect: Prospect;
  resolved_company: string | null;
  resolved_title: string | null;
  hook: string | null;
  personalisation_level: string | null;
  confidence: number | null;
  subject: string | null;
  flags: string[];
  signals: number;
  duration_ms: number | null;
  cost_usd: number | null;
  batch_id?: string | null;
}

export interface StageMeta {
  name: string;
  label: string;
  description: string;
}

export interface RunEvent {
  seq: number;
  ts: string;
  type: string;
  stage: string | null;
  message: string | null;
  data: unknown;
}

/** Real, public prospects prepared for the demo (config/demo_prospects.yaml). */
export interface DemoProspect {
  id: string;
  label: string;
  expect: string;
  prospect: Prospect;
}

/** Bulk input preview (CSV / PDF): nothing runs until the rep confirms. Mirrors app/importers.py. */
export interface ImportRow {
  row: number;
  prospect: Partial<Prospect>;
  issues: string[];
  blocking: boolean;
  selected: boolean;
}

export interface ImportPreview {
  source: "csv" | "pdf";
  rows: ImportRow[];
  notes: string[];
}

export interface Batch {
  id: string;
  created_at: string;
  label: string;
  source: string;
  total: number;
  by_status: Record<string, number>;
}
