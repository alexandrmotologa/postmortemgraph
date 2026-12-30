export type Severity = "SEV1" | "SEV2" | "SEV3" | "SEV4";
export type IncidentStatus = "DRAFT" | "AWAITING_REVIEW" | "APPROVED" | "REJECTED";
export type EventType = "ALERT" | "DEPLOY" | "CHAT" | "LOG" | "MITIGATION" | "RECOVERY";
export type Milestone = "TRIGGER" | "DETECTED" | "MITIGATED" | "RESOLVED";
export type EvidenceStatus = "EVIDENCE_BACKED" | "HYPOTHESIS_UNVERIFIED";
export type ActionCategory = "PREVENT" | "DETECT" | "MITIGATE";
export type ActionPriority = "P0" | "P1" | "P2";
export type ActionStatus = "OPEN" | "IN_PROGRESS" | "DONE";

export interface TimelineEvent {
  id: string;
  raw_line: string;
  line_number: number;
  timestamp_utc: string;
  epoch_seconds: number;
  original_timestamp: string;
  source_timezone: string;
  tz_assumed: boolean;
  date_inherited: boolean;
  actor: string;
  message: string;
  event_type: EventType;
  milestone: Milestone | null;
}

export interface ReliabilityMetrics {
  trigger_at: string | null;
  detected_at: string | null;
  mitigated_at: string | null;
  resolved_at: string | null;
  mttd_minutes: number | null;
  mttm_minutes: number | null;
  mttr_minutes: number | null;
  total_events: number;
  assumed_tz_count: number;
  warnings: string[];
}

export interface WhyNode {
  id: string;
  level: number;
  label: string;
  statement: string;
  supporting_event_ids: string[];
  evidence_status: EvidenceStatus;
  hypothesis_reason: string | null;
}

export interface BlameFinding {
  id: string;
  target_type: "TRANSCRIPT" | "WHY_NODE";
  target_id: string;
  original_text: string;
  matched_phrase: string;
  severity: "HIGH" | "MEDIUM";
  suggested_rewrite: string;
  status: "OPEN" | "REWRITTEN" | "ACKNOWLEDGED";
  resolution_note: string | null;
}

export interface ActionItem {
  id: string;
  category: ActionCategory;
  title: string;
  owner_role: string;
  priority: ActionPriority;
  due_days: 7 | 14 | 30;
  status: ActionStatus;
  source: "GENERATED" | "TRANSCRIPT";
  quality_warning: string | null;
  incident_id?: string | null;
  incident_title?: string | null;
  incident_severity?: Severity | null;
}

export interface PipelineStep {
  node: string;
  label: string;
  status: "COMPLETED" | "PAUSED" | "SKIPPED";
  duration_ms: number;
  summary: string;
}

export interface IncidentRecord {
  id: string;
  workspace_id: string;
  title: string;
  severity: Severity;
  service_name: string;
  status: IncidentStatus;
  incident_date: string;
  default_timezone: string;
  raw_transcript: string;
  summary: string;
  metrics: ReliabilityMetrics;
  timeline: TimelineEvent[];
  whys: WhyNode[];
  blame_findings: BlameFinding[];
  action_items: ActionItem[];
  pipeline_log: PipelineStep[];
  reviewer_name: string | null;
  review_note: string | null;
  approved_at: string | null;
  llm_mode: string;
  created_at: string;
  updated_at: string;
}

export interface SeedIncident {
  slug: string;
  title: string;
  severity: Severity;
  service_name: string;
  incident_date: string;
  default_timezone: string;
  description: string;
  raw_transcript: string;
}

export interface AnalyzePayload {
  title: string;
  severity: Severity;
  service_name: string;
  incident_date: string;
  default_timezone: string;
  raw_transcript: string;
}
