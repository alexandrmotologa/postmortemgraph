"""Markdown report and formula-safe CSV exporters."""

from __future__ import annotations

import csv
import io

from postmortemgraph.models import ActionItem, IncidentRecord


def _safe_csv_cell(value: str | int | None) -> str:
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def _safe_md_inline(value: str) -> str:
    return value.replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()


def export_incident_markdown(incident: IncidentRecord) -> str:
    """Render an incident record into a clean blameless Markdown report."""
    m = incident.metrics
    lines: list[str] = [
        f"# {_safe_md_inline(incident.title)}",
        "",
        f"- Severity: `{incident.severity}`",
        f"- Service: `{_safe_md_inline(incident.service_name)}`",
        f"- Incident date: `{incident.incident_date}`",
        f"- Status: `{incident.status}`",
        f"- Analysis mode: `{incident.llm_mode}`",
    ]
    if incident.reviewer_name:
        lines.append(f"- Engineering lead reviewer: {_safe_md_inline(incident.reviewer_name)}")
    if incident.approved_at:
        lines.append(f"- Approved at (UTC): `{incident.approved_at}`")
    if incident.review_note:
        lines.append(f"- Review note: {_safe_md_inline(incident.review_note)}")

    lines.extend(
        [
            "",
            "## Executive summary",
            "",
            incident.summary,
            "",
            "## Reliability metrics",
            "",
            "| Metric | Value | Timestamp (UTC) |",
            "| --- | --- | --- |",
            f"| Trigger | - | `{m.trigger_at or 'N/A'}` |",
            f"| MTTD (Time to Detect) | `{f'{m.mttd_minutes}m' if m.mttd_minutes is not None else 'N/A'}` | `{m.detected_at or 'N/A'}` |",
            f"| MTTM (Time to Mitigate) | `{f'{m.mttm_minutes}m' if m.mttm_minutes is not None else 'N/A'}` | `{m.mitigated_at or 'N/A'}` |",
            f"| MTTR (Time to Recover) | `{f'{m.mttr_minutes}m' if m.mttr_minutes is not None else 'N/A'}` | `{m.resolved_at or 'N/A'}` |",
        ]
    )

    if m.warnings:
        lines.extend(["", "Timeline notes:"])
        for w in m.warnings:
            lines.append(f"- {_safe_md_inline(w)}")

    lines.extend(
        [
            "",
            "## Normalized UTC timeline",
            "",
            "| ID | UTC timestamp | Source | Milestone | Actor | Message |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for ev in incident.timeline:
        tz_note = f"{ev.source_timezone} (assumed)" if ev.tz_assumed else ev.source_timezone
        lines.append(
            f"| `{ev.id}` | `{ev.timestamp_utc}` | `{tz_note}` | `{ev.milestone or ev.event_type}` | `{_safe_md_inline(ev.actor)}` | {_safe_md_inline(ev.message)} |"
        )

    lines.extend(["", "## 5-Whys causal tree", ""])
    for node in incident.whys:
        ev_refs = ", ".join(f"`{eid}`" for eid in node.supporting_event_ids) if node.supporting_event_ids else "none"
        lines.append(f"### {node.label} [{node.evidence_status}]")
        lines.append("")
        lines.append(node.statement)
        lines.append("")
        lines.append(f"Supporting events: {ev_refs}")
        if node.hypothesis_reason:
            lines.append(f"Verification note: {node.hypothesis_reason}")
        lines.append("")

    if incident.blame_findings:
        lines.extend(["## Blameless language review", ""])
        for bf in incident.blame_findings:
            lines.append(f"- `{bf.id}` ({bf.target_id}, `{bf.status}`): matched `{_safe_md_inline(bf.matched_phrase)}`.")
            lines.append(f"  - Systemic rewrite: {_safe_md_inline(bf.suggested_rewrite)}")
            if bf.resolution_note:
                lines.append(f"  - Note: {_safe_md_inline(bf.resolution_note)}")
        lines.append("")

    lines.extend(
        [
            "## Preventive action items",
            "",
            "| ID | Category | Priority | Due | Owner role | Status | Task |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for act in incident.action_items:
        lines.append(
            f"| `{act.id}` | `{act.category}` | `{act.priority}` | `{act.due_days}d` | {_safe_md_inline(act.owner_role)} | `{act.status}` | {_safe_md_inline(act.title)} |"
        )
        if act.quality_warning:
            lines.append(f"|  | WARNING | - | - | - | - | {_safe_md_inline(act.quality_warning)} |")

    lines.append("")
    return "\n".join(lines)


def export_actions_csv(actions: list[ActionItem]) -> str:
    """Export action items as a spreadsheet formula-safe CSV string."""
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(
        [
            "Action ID",
            "Incident ID",
            "Incident Title",
            "Severity",
            "Category",
            "Priority",
            "Due Days",
            "Status",
            "Owner Role",
            "Title",
            "Quality Warning",
        ]
    )
    for act in actions:
        writer.writerow(
            [
                _safe_csv_cell(act.id),
                _safe_csv_cell(act.incident_id),
                _safe_csv_cell(act.incident_title),
                _safe_csv_cell(act.incident_severity),
                _safe_csv_cell(act.category),
                _safe_csv_cell(act.priority),
                _safe_csv_cell(act.due_days),
                _safe_csv_cell(act.status),
                _safe_csv_cell(act.owner_role),
                _safe_csv_cell(act.title),
                _safe_csv_cell(act.quality_warning),
            ]
        )
    return output.getvalue()
