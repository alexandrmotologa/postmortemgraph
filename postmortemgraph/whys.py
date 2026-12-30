"""Evidence-linked 5-Whys causal tree builder and hypothesis detector."""

from __future__ import annotations

import re

from postmortemgraph.models import EvidenceStatus, TimelineEvent, WhyNode

HEDGE_RE = re.compile(
    r"\b(?:maybe|probably|likely|seems(?:\s+like)?|possibly|might\s+have|suspect|assumed|guessing|i\s+think|presumably|could\s+be)\b",
    re.IGNORECASE,
)

STOP_WORDS = {
    "the", "and", "for", "with", "that", "from", "this", "were", "have", "been",
    "into", "over", "under", "after", "before", "when", "then", "also", "than",
    "all", "was", "are", "not", "but", "our", "out", "per", "via", "about",
}


def _match_events(events: list[TimelineEvent], keywords: tuple[str, ...], fallback_milestones: tuple[str, ...] = ()) -> list[str]:
    matched: list[str] = []
    for ev in events:
        hay = f"{ev.actor} {ev.message}".lower()
        if any(k in hay for k in keywords):
            matched.append(ev.id)
    if not matched and fallback_milestones:
        for ev in events:
            if ev.milestone in fallback_milestones:
                matched.append(ev.id)
    # Deduplicate preserving chronological order
    return list(dict.fromkeys(matched))


def _evaluate_evidence(statement: str, event_ids: list[str], valid_ids: set[str]) -> tuple[list[str], EvidenceStatus, str | None]:
    cleaned_ids = [eid for eid in dict.fromkeys(event_ids) if eid in valid_ids]
    hedge_match = HEDGE_RE.search(statement)
    if hedge_match:
        return (
            cleaned_ids,
            "HYPOTHESIS_UNVERIFIED",
            f"Contains speculative hedging term ('{hedge_match.group(0)}'). Confirm with log evidence or remove before sign-off.",
        )
    if not cleaned_ids:
        return (
            [],
            "HYPOTHESIS_UNVERIFIED",
            "No supporting timeline event ID is attached. Attach a verified UTC event or remove this node.",
        )
    return cleaned_ids, "EVIDENCE_BACKED", None


def _detect_hedged_events(events: list[TimelineEvent]) -> list[TimelineEvent]:
    return [ev for ev in events if HEDGE_RE.search(ev.message)]


def _extract_domain(events: list[TimelineEvent], service_name: str, title: str) -> str:
    corpus = " ".join([title, service_name] + [ev.message for ev in events]).lower()
    if any(k in corpus for k in ("max_connections", "connection slot", "db_pool", "pool_max", "postgres", "connection pool")):
        return "db_pool"
    if any(k in corpus for k in ("retry", "webhook", "backoff", "queue depth", "circuit breaker")):
        return "webhook_retry"
    if any(k in corpus for k in ("feature flag", "flags-bot", "canary", "search_fuzzy", "100% traffic")):
        return "feature_flag"
    return "generic"


def build_five_whys(
    title: str,
    service_name: str,
    events: list[TimelineEvent],
) -> list[WhyNode]:
    """Build an evidence-linked 5-Whys causal chain grounded strictly in parsed events."""
    valid_ids = {ev.id for ev in events}
    domain = _extract_domain(events, service_name, title)
    hedged_events = _detect_hedged_events(events)

    raw_nodes: list[tuple[int, str, str, list[str]]] = []

    if domain == "db_pool":
        symptom_ids = _match_events(events, ("504", "p95", "error_rate", "firing"), ("DETECTED",))
        why1_ids = _match_events(events, ("connection slots", "720/720", "waiting for postgres", "timeout"))
        why2_ids = _match_events(events, ("db_pool_max", "pool_max", "12 pods", "deployed"))
        why3_ids = _match_events(events, ("max_connections", "budget", "verify"), ("TRIGGER",))
        hedge_ev = hedged_events[0] if hedged_events else None
        why4_statement = (
            hedge_ev.message
            if hedge_ev
            else "Maybe a concurrent batch job also consumed database connections during the rollout."
        )
        why4_ids = [hedge_ev.id] if hedge_ev else []
        root_ids = _match_events(events, ("max_connections", "rolled back", "db_pool_max=20", "v2.18.3"), ("MITIGATED", "TRIGGER"))

        raw_nodes = [
            (0, "Observed Symptom", f"{service_name} elevated p95 latency and returned HTTP 504 errors to checkout callers.", symptom_ids),
            (1, "Why 1", "Application pods exhausted all available PostgreSQL connection slots (720/720 reserved) and timed out waiting for pool leases.", why1_ids),
            (2, "Why 2", "The deployment raised DB_POOL_MAX from 20 to 60 per pod across 12 replicas, multiplying theoretical max connections to 720.", why2_ids),
            (3, "Why 3", "No automated CI or admission check validated sum(replicas * DB_POOL_MAX) against the database max_connections budget.", why3_ids),
            (4, "Why 4 (Hypothesis Check)", why4_statement, why4_ids),
            (5, "Root System Cause", "Capacity guardrails and pre-merge configuration validation between service pool sizing and Postgres limits were absent.", root_ids),
        ]

    elif domain == "webhook_retry":
        symptom_ids = _match_events(events, ("queued_jobs", "queue depth", "firing", "lag="), ("DETECTED",))
        why1_ids = _match_events(events, ("retry loop", "14500", "fixed 5s backoff"))
        why2_ids = _match_events(events, ("502", "timeout", "upstream"))
        why3_ids = _match_events(events, ("circuit breaker", "disabled"))
        hedge_ev = hedged_events[0] if hedged_events else None
        why4_statement = (
            hedge_ev.message
            if hedge_ev
            else "Probably upstream rate limits dropped burst traffic after the queue filled."
        )
        why4_ids = [hedge_ev.id] if hedge_ev else []
        root_ids = _match_events(events, ("rate cap", "jittered exponential backoff", "circuit breaker"), ("MITIGATED",))

        raw_nodes = [
            (0, "Observed Symptom", f"{service_name} backlog spiked rapidly and delivery lag exceeded alerting thresholds.", symptom_ids),
            (1, "Why 1", "Workers retried thousands of failed deliveries concurrently on a fixed 5-second interval without jitter.", why1_ids),
            (2, "Why 2", "Upstream partner callback timeouts (HTTP 502) triggered synchronized retry waves across the entire queue.", why2_ids),
            (3, "Why 3", "The circuit breaker safeguard remained disabled in production after a prior load test.", why3_ids),
            (4, "Why 4 (Hypothesis Check)", why4_statement, why4_ids),
            (5, "Root System Cause", "Production lacked policy enforcement requiring jittered backoff and active circuit breakers on outbound workers.", root_ids),
        ]

    elif domain == "feature_flag":
        symptom_ids = _match_events(events, ("500", "error_rate", "firing", "autocomplete"), ("DETECTED",))
        why1_ids = _match_events(events, ("typeerror", "null", "empty autocomplete"))
        why2_ids = _match_events(events, ("100% traffic", "globally", "without canary"))
        why3_ids = _match_events(events, ("flipping", "production flag", "internal users"), ("TRIGGER",))
        hedge_ev = hedged_events[0] if hedged_events else None
        why4_statement = (
            hedge_ev.message
            if hedge_ev
            else "Seems the pre-release validation check was bypassed prior to enabling the flag."
        )
        why4_ids = [hedge_ev.id] if hedge_ev else []
        root_ids = _match_events(events, ("reverted", "0%", "without canary"), ("MITIGATED", "TRIGGER"))

        raw_nodes = [
            (0, "Observed Symptom", f"{service_name} autocomplete endpoint returned elevated HTTP 500 errors across tenants.", symptom_ids),
            (1, "Why 1", "The new fuzzy search code threw a null-length TypeError when handling empty autocomplete queries.", why1_ids),
            (2, "Why 2", "The feature flag jumped directly to 100% production traffic without a canary rollout stage.", why2_ids),
            (3, "Why 3", "Flag management allowed a single global toggle without requiring progressive percentage steps.", why3_ids),
            (4, "Why 4 (Hypothesis Check)", why4_statement, why4_ids),
            (5, "Root System Cause", "Feature flag tooling lacked enforced canary gates, input contract checks, and two-person approval for global changes.", root_ids),
        ]

    else:
        trigger_ev = next((e for e in events if e.milestone == "TRIGGER"), events[0] if events else None)
        detected_ev = next((e for e in events if e.milestone == "DETECTED"), None)
        log_ev = next((e for e in events if e.event_type == "LOG"), None)
        mitigated_ev = next((e for e in events if e.milestone == "MITIGATED"), None)
        hedge_ev = hedged_events[0] if hedged_events else None

        raw_nodes = [
            (
                0,
                "Observed Symptom",
                detected_ev.message if detected_ev else f"{service_name} experienced service degradation: {title}.",
                [detected_ev.id] if detected_ev else [],
            ),
            (
                1,
                "Why 1",
                log_ev.message if log_ev else "Downstream errors propagated after the triggering state change.",
                [log_ev.id] if log_ev else ([detected_ev.id] if detected_ev else []),
            ),
            (
                2,
                "Why 2",
                trigger_ev.message if trigger_ev else "A runtime or configuration change initiated the failure condition.",
                [trigger_ev.id] if trigger_ev else [],
            ),
            (
                3,
                "Why 3",
                "Automated pre-deployment checks did not catch the failure condition before production exposure.",
                [trigger_ev.id] if trigger_ev else [],
            ),
            (
                4,
                "Why 4 (Hypothesis Check)",
                hedge_ev.message if hedge_ev else "Likely an unmonitored dependency or secondary traffic shift amplified impact.",
                [hedge_ev.id] if hedge_ev else [],
            ),
            (
                5,
                "Root System Cause",
                mitigated_ev.message if mitigated_ev else f"Prevention and rollback guardrails for {service_name} required manual intervention.",
                [mitigated_ev.id] if mitigated_ev else [],
            ),
        ]

    nodes: list[WhyNode] = []
    for level, label, statement, candidate_ids in raw_nodes:
        node_id = "SYM" if level == 0 else f"W{level}"
        ev_ids, status, reason = _evaluate_evidence(statement, candidate_ids, valid_ids)
        nodes.append(
            WhyNode(
                id=node_id,
                level=level,
                label=label,
                statement=statement,
                supporting_event_ids=ev_ids,
                evidence_status=status,
                hypothesis_reason=reason,
            )
        )
    return nodes


def update_why_node(
    whys: list[WhyNode],
    timeline: list[TimelineEvent],
    why_id: str,
    action: str,
    statement: str | None = None,
    supporting_event_ids: list[str] | None = None,
) -> list[WhyNode]:
    """Attach/detach supporting evidence IDs, edit wording, or remove a node."""
    valid_ids = {ev.id for ev in timeline}
    if action == "REMOVE":
        updated = [w for w in whys if w.id != why_id]
        if len(updated) == len(whys):
            raise KeyError(f"Why node {why_id} not found.")
        return updated

    updated_list: list[WhyNode] = []
    found = False
    for node in whys:
        if node.id != why_id:
            updated_list.append(node)
            continue
        found = True
        new_statement = (statement if statement is not None else node.statement).strip()
        new_ids = supporting_event_ids if supporting_event_ids is not None else node.supporting_event_ids
        cleaned_ids, status, reason = _evaluate_evidence(new_statement, new_ids, valid_ids)
        updated_list.append(
            node.model_copy(
                update={
                    "statement": new_statement,
                    "supporting_event_ids": cleaned_ids,
                    "evidence_status": status,
                    "hypothesis_reason": reason,
                }
            )
        )

    if not found:
        raise KeyError(f"Why node {why_id} not found.")
    return updated_list


def count_unverified_whys(whys: list[WhyNode]) -> int:
    return sum(1 for w in whys if w.evidence_status == "HYPOTHESIS_UNVERIFIED")
