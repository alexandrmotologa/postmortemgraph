"""Pydantic v2 domain and API schemas for postmortemgraph."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Severity = Literal["SEV1", "SEV2", "SEV3", "SEV4"]
IncidentStatus = Literal["DRAFT", "AWAITING_REVIEW", "APPROVED", "REJECTED"]
EventType = Literal["ALERT", "DEPLOY", "CHAT", "LOG", "MITIGATION", "RECOVERY"]
Milestone = Literal["TRIGGER", "DETECTED", "MITIGATED", "RESOLVED"]
EvidenceStatus = Literal["EVIDENCE_BACKED", "HYPOTHESIS_UNVERIFIED"]
ActionCategory = Literal["PREVENT", "DETECT", "MITIGATE"]
ActionPriority = Literal["P0", "P1", "P2"]
ActionStatus = Literal["OPEN", "IN_PROGRESS", "DONE"]
BlameSeverity = Literal["HIGH", "MEDIUM"]


class TimelineEvent(BaseModel):
    id: str
    raw_line: str
    line_number: int
    timestamp_utc: str
    epoch_seconds: float
    original_timestamp: str
    source_timezone: str
    tz_assumed: bool = False
    date_inherited: bool = False
    actor: str = "system"
    message: str
    event_type: EventType = "CHAT"
    milestone: Milestone | None = None


class ReliabilityMetrics(BaseModel):
    trigger_at: str | None = None
    detected_at: str | None = None
    mitigated_at: str | None = None
    resolved_at: str | None = None
    mttd_minutes: int | None = None
    mttm_minutes: int | None = None
    mttr_minutes: int | None = None
    total_events: int = 0
    assumed_tz_count: int = 0
    warnings: list[str] = Field(default_factory=list)


class WhyNode(BaseModel):
    id: str
    level: int = Field(ge=0, le=5)
    label: str
    statement: str
    supporting_event_ids: list[str] = Field(default_factory=list)
    evidence_status: EvidenceStatus
    hypothesis_reason: str | None = None


class BlameFinding(BaseModel):
    id: str
    target_type: Literal["TRANSCRIPT", "WHY_NODE"]
    target_id: str
    original_text: str
    matched_phrase: str
    severity: BlameSeverity = "HIGH"
    suggested_rewrite: str
    status: Literal["OPEN", "REWRITTEN", "ACKNOWLEDGED"] = "OPEN"
    resolution_note: str | None = None


class ActionItem(BaseModel):
    id: str
    category: ActionCategory
    title: str
    owner_role: str
    priority: ActionPriority
    due_days: Literal[7, 14, 30]
    status: ActionStatus = "OPEN"
    source: Literal["GENERATED", "TRANSCRIPT"] = "GENERATED"
    quality_warning: str | None = None
    incident_id: str | None = None
    incident_title: str | None = None
    incident_severity: Severity | None = None


class PipelineStep(BaseModel):
    node: str
    label: str
    status: Literal["COMPLETED", "PAUSED", "SKIPPED"]
    duration_ms: int
    summary: str


class IncidentRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    workspace_id: str
    title: str
    severity: Severity
    service_name: str
    status: IncidentStatus
    incident_date: str
    default_timezone: str
    raw_transcript: str
    summary: str
    metrics: ReliabilityMetrics
    timeline: list[TimelineEvent]
    whys: list[WhyNode]
    blame_findings: list[BlameFinding]
    action_items: list[ActionItem]
    pipeline_log: list[PipelineStep]
    reviewer_name: str | None = None
    review_note: str | None = None
    approved_at: str | None = None
    llm_mode: str = "deterministic"
    created_at: str
    updated_at: str


class SeedIncident(BaseModel):
    slug: str
    title: str
    severity: Severity
    service_name: str
    incident_date: str
    default_timezone: str
    description: str
    raw_transcript: str


class AnalyzeRequest(BaseModel):
    title: str = Field(min_length=3, max_length=240)
    severity: Severity = "SEV2"
    service_name: str = Field(min_length=1, max_length=120)
    incident_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    default_timezone: str = Field(default="UTC", min_length=2, max_length=64)
    raw_transcript: str = Field(min_length=20, max_length=25000)

    @field_validator("title", "service_name", "default_timezone", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class UpdateWhyRequest(BaseModel):
    why_id: str = Field(min_length=2, max_length=24)
    action: Literal["UPDATE", "REMOVE"] = "UPDATE"
    statement: str | None = Field(default=None, min_length=5, max_length=500)
    supporting_event_ids: list[str] | None = None


class UpdateBlameRequest(BaseModel):
    finding_id: str = Field(min_length=2, max_length=32)
    action: Literal["REWRITE", "ACKNOWLEDGE", "REOPEN"]
    custom_rewrite: str | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=300)


class ReviewRequest(BaseModel):
    decision: Literal["APPROVE", "REJECT"]
    reviewer_name: str = Field(min_length=2, max_length=100)
    note: str | None = Field(default=None, max_length=500)


class UpdateActionRequest(BaseModel):
    status: ActionStatus | None = None
    title: str | None = Field(default=None, min_length=3, max_length=240)
    owner_role: str | None = Field(default=None, min_length=2, max_length=120)
    priority: ActionPriority | None = None
    due_days: Literal[7, 14, 30] | None = None


class IncidentListResponse(BaseModel):
    items: list[IncidentRecord]
    total: int
    limit: int
    offset: int


class ActionListResponse(BaseModel):
    items: list[ActionItem]
    total: int
    total_incidents: int = 0
    truncated: bool = False
