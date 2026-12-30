"""LangGraph StateGraph orchestrating the postmortem pipeline and lead sign-off gate."""

from __future__ import annotations

import time
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from postmortemgraph.actions import extract_and_draft_actions
from postmortemgraph.blameless import count_open_blame_findings, scan_blame_language
from postmortemgraph.config import Settings
from postmortemgraph.llm import maybe_refine_summary
from postmortemgraph.models import (
    ActionItem,
    AnalyzeRequest,
    BlameFinding,
    IncidentRecord,
    PipelineStep,
    ReliabilityMetrics,
    TimelineEvent,
    WhyNode,
)
from postmortemgraph.timeline import parse_timeline
from postmortemgraph.whys import build_five_whys, count_unverified_whys


class PostmortemState(TypedDict, total=False):
    incident_id: str
    workspace_id: str
    title: str
    severity: str
    service_name: str
    incident_date: str
    default_timezone: str
    raw_transcript: str
    timeline: list[dict[str, Any]]
    metrics: dict[str, Any]
    whys: list[dict[str, Any]]
    blame_findings: list[dict[str, Any]]
    action_items: list[dict[str, Any]]
    summary: str
    llm_mode: str
    pipeline_log: list[dict[str, Any]]
    status: str
    reviewer_name: str | None
    review_note: str | None
    approved_at: str | None


def _utc_now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _build_compiled_graph(settings: Settings, checkpointer: MemorySaver):
    def node_parse_timeline(state: PostmortemState) -> dict[str, Any]:
        started = time.perf_counter()
        events, metrics = parse_timeline(
            state["raw_transcript"],
            state["incident_date"],
            state["default_timezone"],
        )
        duration_ms = max(1, int((time.perf_counter() - started) * 1000))
        step = PipelineStep(
            node="parse_timeline",
            label="UTC Timeline & Reliability Metrics",
            status="COMPLETED",
            duration_ms=duration_ms,
            summary=(
                f"Normalized {metrics.total_events} event(s) to UTC. "
                f"MTTD={metrics.mttd_minutes if metrics.mttd_minutes is not None else 'N/A'}m, "
                f"MTTM={metrics.mttm_minutes if metrics.mttm_minutes is not None else 'N/A'}m, "
                f"MTTR={metrics.mttr_minutes if metrics.mttr_minutes is not None else 'N/A'}m."
            ),
        )
        log = list(state.get("pipeline_log", [])) + [step.model_dump()]
        return {
            "timeline": [ev.model_dump() for ev in events],
            "metrics": metrics.model_dump(),
            "pipeline_log": log,
        }

    def node_build_5_whys(state: PostmortemState) -> dict[str, Any]:
        started = time.perf_counter()
        events = [TimelineEvent.model_validate(e) for e in state["timeline"]]
        whys = build_five_whys(state["title"], state["service_name"], events)
        unverified = count_unverified_whys(whys)
        backed = len(whys) - unverified
        duration_ms = max(1, int((time.perf_counter() - started) * 1000))
        step = PipelineStep(
            node="build_5_whys",
            label="Evidence-Linked 5-Whys Tree",
            status="COMPLETED",
            duration_ms=duration_ms,
            summary=f"Built {len(whys)} causal nodes ({backed} evidence-backed, {unverified} unverified hypothesis).",
        )
        log = list(state.get("pipeline_log", [])) + [step.model_dump()]
        return {
            "whys": [w.model_dump() for w in whys],
            "pipeline_log": log,
        }

    def node_verify_and_deblame(state: PostmortemState) -> dict[str, Any]:
        started = time.perf_counter()
        events = [TimelineEvent.model_validate(e) for e in state["timeline"]]
        whys = [WhyNode.model_validate(w) for w in state["whys"]]
        metrics = ReliabilityMetrics.model_validate(state["metrics"])
        findings = scan_blame_language(events, whys)
        summary, llm_mode = maybe_refine_summary(settings, state["title"], state["service_name"], metrics, whys)
        duration_ms = max(1, int((time.perf_counter() - started) * 1000))
        step = PipelineStep(
            node="verify_and_deblame",
            label="Blameless Language & Evidence Audit",
            status="COMPLETED",
            duration_ms=duration_ms,
            summary=f"Flagged {len(findings)} blame-language finding(s) with systemic rewrites. Mode: {llm_mode}.",
        )
        log = list(state.get("pipeline_log", [])) + [step.model_dump()]
        return {
            "blame_findings": [f.model_dump() for f in findings],
            "summary": summary,
            "llm_mode": llm_mode,
            "pipeline_log": log,
        }

    def node_draft_action_items(state: PostmortemState) -> dict[str, Any]:
        started = time.perf_counter()
        metrics = ReliabilityMetrics.model_validate(state["metrics"])
        whys = [WhyNode.model_validate(w) for w in state["whys"]]
        actions = extract_and_draft_actions(state["raw_transcript"], state["service_name"], metrics, whys)
        flagged = sum(1 for a in actions if a.quality_warning)
        duration_ms = max(1, int((time.perf_counter() - started) * 1000))
        step = PipelineStep(
            node="draft_action_items",
            label="Prevent / Detect / Mitigate Action Plan",
            status="COMPLETED",
            duration_ms=duration_ms,
            summary=f"Drafted {len(actions)} action item(s) ({flagged} flagged for vague wording).",
        )
        log = list(state.get("pipeline_log", [])) + [step.model_dump()]
        return {
            "action_items": [a.model_dump() for a in actions],
            "pipeline_log": log,
            "status": "AWAITING_REVIEW",
        }

    def node_lead_review(state: PostmortemState) -> dict[str, Any]:
        decision_payload = interrupt(
            {
                "incident_id": state["incident_id"],
                "status": "AWAITING_REVIEW",
                "message": "Engineering Lead Sign-Off required before publishing this postmortem.",
            }
        )
        decision = str(decision_payload.get("decision", "APPROVE")).upper()
        reviewer = str(decision_payload.get("reviewer_name", "Engineering Lead")).strip()
        note = decision_payload.get("note")
        new_status = "APPROVED" if decision == "APPROVE" else "REJECTED"
        approved_at = _utc_now_iso() if new_status == "APPROVED" else None
        step = PipelineStep(
            node="lead_review",
            label="Engineering Lead Approval Gate",
            status="COMPLETED",
            duration_ms=1,
            summary=f"{new_status} by {reviewer}.",
        )
        log = list(state.get("pipeline_log", [])) + [step.model_dump()]
        return {
            "status": new_status,
            "reviewer_name": reviewer,
            "review_note": str(note).strip() if note else None,
            "approved_at": approved_at,
            "pipeline_log": log,
        }

    def node_publish_report(state: PostmortemState) -> dict[str, Any]:
        status = state.get("status", "APPROVED")
        step = PipelineStep(
            node="publish_report",
            label="Report Snapshot & Export Lock",
            status="COMPLETED" if status == "APPROVED" else "SKIPPED",
            duration_ms=1,
            summary=(
                "Snapshot locked for A4 print, Markdown, and CSV export."
                if status == "APPROVED"
                else "Draft returned for revision after lead rejection."
            ),
        )
        log = list(state.get("pipeline_log", [])) + [step.model_dump()]
        return {"pipeline_log": log}

    builder = StateGraph(PostmortemState)
    builder.add_node("parse_timeline", node_parse_timeline)
    builder.add_node("build_5_whys", node_build_5_whys)
    builder.add_node("verify_and_deblame", node_verify_and_deblame)
    builder.add_node("draft_action_items", node_draft_action_items)
    builder.add_node("lead_review", node_lead_review)
    builder.add_node("publish_report", node_publish_report)

    builder.add_edge(START, "parse_timeline")
    builder.add_edge("parse_timeline", "build_5_whys")
    builder.add_edge("build_5_whys", "verify_and_deblame")
    builder.add_edge("verify_and_deblame", "draft_action_items")
    builder.add_edge("draft_action_items", "lead_review")
    builder.add_edge("lead_review", "publish_report")
    builder.add_edge("publish_report", END)

    return builder.compile(checkpointer=checkpointer)


class PostmortemEngine:
    """Thread-safe wrapper managing compiled LangGraph runs and HITL sign-off."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.checkpointer = MemorySaver()
        self.graph = _build_compiled_graph(settings, self.checkpointer)

    def _new_incident_id(self) -> str:
        return f"inc-{uuid.uuid4().hex[:10]}"

    def _initial_state(self, incident_id: str, workspace_id: str, req: AnalyzeRequest) -> PostmortemState:
        return {
            "incident_id": incident_id,
            "workspace_id": workspace_id,
            "title": req.title,
            "severity": req.severity,
            "service_name": req.service_name,
            "incident_date": req.incident_date,
            "default_timezone": req.default_timezone,
            "raw_transcript": req.raw_transcript,
            "pipeline_log": [],
        }

    def _state_to_record(self, state: dict[str, Any]) -> IncidentRecord:
        now_iso = _utc_now_iso()
        log_entries = [PipelineStep.model_validate(s) for s in state.get("pipeline_log", [])]
        if state.get("status") == "AWAITING_REVIEW" and not any(s.node == "lead_review" for s in log_entries):
            log_entries.append(
                PipelineStep(
                    node="lead_review",
                    label="Engineering Lead Approval Gate",
                    status="PAUSED",
                    duration_ms=0,
                    summary="Paused via LangGraph interrupt() awaiting Engineering Lead sign-off.",
                )
            )
        return IncidentRecord(
            id=state["incident_id"],
            workspace_id=state["workspace_id"],
            title=state["title"],
            severity=state["severity"],
            service_name=state["service_name"],
            status=state.get("status", "AWAITING_REVIEW"),
            incident_date=state["incident_date"],
            default_timezone=state["default_timezone"],
            raw_transcript=state["raw_transcript"],
            summary=state.get("summary", ""),
            metrics=ReliabilityMetrics.model_validate(state["metrics"]),
            timeline=[TimelineEvent.model_validate(e) for e in state["timeline"]],
            whys=[WhyNode.model_validate(w) for w in state["whys"]],
            blame_findings=[BlameFinding.model_validate(b) for b in state["blame_findings"]],
            action_items=[ActionItem.model_validate(a) for a in state["action_items"]],
            pipeline_log=log_entries,
            reviewer_name=state.get("reviewer_name"),
            review_note=state.get("review_note"),
            approved_at=state.get("approved_at"),
            llm_mode=state.get("llm_mode", "deterministic"),
            created_at=now_iso,
            updated_at=now_iso,
        )

    def run(self, workspace_id: str, req: AnalyzeRequest) -> IncidentRecord:
        incident_id = self._new_incident_id()
        config = {"configurable": {"thread_id": incident_id}}
        self.graph.invoke(self._initial_state(incident_id, workspace_id, req), config=config)
        snapshot = self.graph.get_state(config)
        return self._state_to_record(dict(snapshot.values))

    def stream(self, workspace_id: str, req: AnalyzeRequest) -> Iterator[tuple[str, dict[str, Any]]]:
        incident_id = self._new_incident_id()
        config = {"configurable": {"thread_id": incident_id}}
        yield ("started", {"incident_id": incident_id, "status": "RUNNING"})

        for chunk in self.graph.stream(
            self._initial_state(incident_id, workspace_id, req),
            config=config,
            stream_mode="updates",
        ):
            for node_name, update in chunk.items():
                if node_name == "__interrupt__":
                    yield (
                        "paused",
                        {
                            "incident_id": incident_id,
                            "node": "lead_review",
                            "label": "Engineering Lead Approval Gate",
                            "status": "PAUSED",
                            "summary": "Paused via LangGraph interrupt() awaiting Engineering Lead sign-off.",
                        },
                    )
                    continue
                log_list = update.get("pipeline_log") if isinstance(update, dict) else None
                if log_list:
                    latest = log_list[-1]
                    yield ("step", latest)

        snapshot = self.graph.get_state(config)
        record = self._state_to_record(dict(snapshot.values))
        yield ("completed", record.model_dump())

    def forget_thread(self, incident_id: str) -> None:
        """Evict a thread checkpoint from MemorySaver to prevent unbounded RAM growth."""
        try:
            delete_fn = getattr(self.checkpointer, "delete_thread", None)
            if callable(delete_fn):
                delete_fn(incident_id)
        except Exception:
            pass

    def sync_thread_state(self, incident_id: str, updates: dict[str, Any]) -> None:
        """Keep an active in-memory LangGraph checkpoint aligned with DB mutations."""
        config = {"configurable": {"thread_id": incident_id}}
        try:
            existing = self.graph.get_state(config)
            if existing and existing.next:
                self.graph.update_state(config, updates)
        except Exception:
            pass

    def apply_review(
        self,
        incident: IncidentRecord,
        decision: str,
        reviewer_name: str,
        note: str | None = None,
    ) -> IncidentRecord:
        if decision == "APPROVE":
            open_blame = count_open_blame_findings(incident.blame_findings)
            if open_blame > 0:
                raise ValueError(
                    f"Cannot approve while {open_blame} blame-language warning(s) remain open. Apply systemic rewrites or acknowledge them first."
                )

        config = {"configurable": {"thread_id": incident.id}}
        existing_state = self.graph.get_state(config)

        # Resume the live LangGraph interrupt when checkpoint exists in memory
        if existing_state and existing_state.next:
            self.graph.invoke(
                Command(
                    resume={
                        "decision": decision,
                        "reviewer_name": reviewer_name,
                        "note": note,
                    }
                ),
                config=config,
            )
            snapshot = self.graph.get_state(config)
            values = dict(snapshot.values)
            new_log = [PipelineStep.model_validate(s) for s in values.get("pipeline_log", [])]
            self.forget_thread(incident.id)
            return incident.model_copy(
                update={
                    "status": values.get("status", "APPROVED" if decision == "APPROVE" else "REJECTED"),
                    "reviewer_name": reviewer_name,
                    "review_note": note.strip() if note else None,
                    "approved_at": values.get("approved_at"),
                    "pipeline_log": new_log,
                    "updated_at": _utc_now_iso(),
                }
            )

        # Stateless serverless fallback: apply exact same gate logic directly on persisted record
        new_status = "APPROVED" if decision == "APPROVE" else "REJECTED"
        now_iso = _utc_now_iso()
        log = [s for s in incident.pipeline_log if s.node not in ("lead_review", "publish_report")]
        log.append(
            PipelineStep(
                node="lead_review",
                label="Engineering Lead Approval Gate",
                status="COMPLETED",
                duration_ms=1,
                summary=f"{new_status} by {reviewer_name}.",
            )
        )
        log.append(
            PipelineStep(
                node="publish_report",
                label="Report Snapshot & Export Lock",
                status="COMPLETED" if new_status == "APPROVED" else "SKIPPED",
                duration_ms=1,
                summary=(
                    "Snapshot locked for A4 print, Markdown, and CSV export."
                    if new_status == "APPROVED"
                    else "Draft returned for revision after lead rejection."
                ),
            )
        )
        self.forget_thread(incident.id)
        return incident.model_copy(
            update={
                "status": new_status,
                "reviewer_name": reviewer_name,
                "review_note": note.strip() if note else None,
                "approved_at": now_iso if new_status == "APPROVED" else None,
                "pipeline_log": log,
                "updated_at": now_iso,
            }
        )
