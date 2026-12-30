"""Action item extractor and specificity quality validator."""

from __future__ import annotations

import re

from postmortemgraph.models import ActionCategory, ActionItem, ActionPriority, ReliabilityMetrics, WhyNode

ACTION_LINE_RE = re.compile(r"^\s*(?:ACTION|TODO|FOLLOW[- ]?UP)\s*:\s*(.+)$", re.IGNORECASE)

VAGUE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^improve\s+(?:monitoring|logging|alerting|testing|docs|documentation|observability|process)\.?$", re.IGNORECASE),
    re.compile(r"^add\s+(?:alerts|monitoring|tests|checks|logs|docs)\.?$", re.IGNORECASE),
    re.compile(r"^be\s+more\s+careful\.?$", re.IGNORECASE),
    re.compile(r"^fix\s+(?:docs|monitoring|tests|alerts|bug)\.?$", re.IGNORECASE),
    re.compile(r"^update\s+(?:docs|runbook|monitoring)\.?$", re.IGNORECASE),
)


def evaluate_action_quality(title: str) -> str | None:
    cleaned = title.strip()
    if len(cleaned) < 22:
        return "Too brief to verify completion. Specify the target service, guardrail, and acceptance criteria."
    for pat in VAGUE_PATTERNS:
        if pat.match(cleaned):
            return "Vague action stub. Replace with a concrete task, threshold, or automated CI check."
    words = cleaned.split()
    if len(words) < 4:
        return "Add measurable detail (what changes, where it runs, and how completion is verified)."
    return None


def _infer_category(title: str) -> ActionCategory:
    low = title.lower()
    if any(k in low for k in ("alert", "monitor", "dashboard", "slo", "detect", "metric", "paging")):
        return "DETECT"
    if any(k in low for k in ("rollback", "rate cap", "circuit breaker", "canary", "revert", "mitigat", "kill switch", "fallback")):
        return "MITIGATE"
    return "PREVENT"


def _infer_priority(category: ActionCategory, has_warning: bool) -> ActionPriority:
    if has_warning:
        return "P2"
    if category == "PREVENT":
        return "P0"
    if category == "MITIGATE":
        return "P1"
    return "P1"


def _infer_owner(service_name: str, category: ActionCategory) -> str:
    if category == "DETECT":
        return "SRE Observability Lead"
    if category == "MITIGATE":
        return f"{service_name} On-Call Lead"
    return f"{service_name} Platform Lead"


def extract_and_draft_actions(
    raw_transcript: str,
    service_name: str,
    metrics: ReliabilityMetrics,
    whys: list[WhyNode],
) -> list[ActionItem]:
    """Extract explicit transcript actions and append concrete systemic items."""
    items: list[ActionItem] = []
    seen_titles: set[str] = set()
    counter = 1

    # 1. Explicit ACTION / TODO lines from raw transcript
    for line in raw_transcript.splitlines():
        match = ACTION_LINE_RE.match(line)
        if not match:
            continue
        title = match.group(1).strip()
        if not title or title.lower() in seen_titles:
            continue
        seen_titles.add(title.lower())
        warning = evaluate_action_quality(title)
        cat = _infer_category(title)
        priority = _infer_priority(cat, warning is not None)
        due_days = 7 if priority == "P0" else (14 if priority == "P1" else 30)
        items.append(
            ActionItem(
                id=f"ACT{counter:02d}",
                category=cat,
                title=title,
                owner_role=_infer_owner(service_name, cat),
                priority=priority,
                due_days=due_days,  # type: ignore[arg-type]
                status="OPEN",
                source="TRANSCRIPT",
                quality_warning=warning,
            )
        )
        counter += 1

    # 2. Ensure at least one concrete item per category (PREVENT, DETECT, MITIGATE)
    existing_cats = {i.category for i in items}
    corpus = " ".join([service_name] + [w.statement for w in whys]).lower()

    if "PREVENT" not in existing_cats:
        if "pool" in corpus or "max_connections" in corpus:
            title = f"Add CI policy verifying {service_name} replicas * DB_POOL_MAX stays under 75% of Postgres max_connections"
        elif "retry" in corpus or "backoff" in corpus:
            title = f"Enforce jittered exponential backoff and config lint checks for {service_name} outbound workers"
        elif "flag" in corpus or "canary" in corpus:
            title = f"Require staged canary progression and schema validation before enabling {service_name} flags"
        else:
            title = f"Add automated pre-merge configuration validation covering the failure path in {service_name}"
        items.append(
            ActionItem(
                id=f"ACT{counter:02d}",
                category="PREVENT",
                title=title,
                owner_role=f"{service_name} Platform Lead",
                priority="P0",
                due_days=7,
                status="OPEN",
                source="GENERATED",
                quality_warning=evaluate_action_quality(title),
            )
        )
        counter += 1

    if "DETECT" not in existing_cats:
        mttd_note = f" (current MTTD: {metrics.mttd_minutes}m)" if metrics.mttd_minutes is not None else ""
        if "pool" in corpus or "connection" in corpus:
            title = f"Configure high-severity paging alert when Postgres active connections exceed 80% saturation for 2 minutes{mttd_note}"
        elif "queue" in corpus or "retry" in corpus:
            title = f"Page on-call when {service_name} dead-letter queue grows by >500 jobs/min or lag exceeds 3 minutes{mttd_note}"
        else:
            title = f"Add SLO burn-rate alert on {service_name} HTTP 5xx ratio >2% sustained for 2 minutes{mttd_note}"
        items.append(
            ActionItem(
                id=f"ACT{counter:02d}",
                category="DETECT",
                title=title,
                owner_role="SRE Observability Lead",
                priority="P1",
                due_days=14,
                status="OPEN",
                source="GENERATED",
                quality_warning=evaluate_action_quality(title),
            )
        )
        counter += 1

    if "MITIGATE" not in existing_cats:
        if "pool" in corpus or "connection" in corpus:
            title = f"Enable automated deployment rollback when {service_name} p95 latency stays above 2s for 3 minutes post-release"
        elif "flag" in corpus or "canary" in corpus:
            title = f"Wire automated feature-flag kill switch triggered when {service_name} 5xx rate exceeds 2% during canary"
        else:
            title = f"Document and test one-command rollback runbook for {service_name} reducing mitigation time under 10 minutes"
        items.append(
            ActionItem(
                id=f"ACT{counter:02d}",
                category="MITIGATE",
                title=title,
                owner_role=f"{service_name} On-Call Lead",
                priority="P1",
                due_days=14,
                status="OPEN",
                source="GENERATED",
                quality_warning=evaluate_action_quality(title),
            )
        )

    return items
