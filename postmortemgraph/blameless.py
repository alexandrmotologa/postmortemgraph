"""Blameless language scanner and systemic rewrite engine."""

from __future__ import annotations

import re

from postmortemgraph.models import BlameFinding, TimelineEvent, WhyNode

_BLAME_RULES: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (
        re.compile(
            r"\b(?:@?[a-zA-Z]{2,20})\s+(?:forgot|neglected|failed)\s+to\s+[^.,;\n]+",
            re.IGNORECASE,
        ),
        "HIGH",
        "Missing automated pre-merge validation allowed an unverified configuration change to reach production.",
    ),
    (
        re.compile(r"\b(?:careless|negligent|sloppy|reckless)\s+(?:engineer|dev|developer|operator|on-call|team\s+member)\b", re.IGNORECASE),
        "HIGH",
        "Production safeguards did not block or detect the risky configuration state before rollout.",
    ),
    (
        re.compile(r"\b(?:human\s+mistake|human\s+error|user\s+error|operator\s+error)\b", re.IGNORECASE),
        "HIGH",
        "Workflow lacked automated guardrails and staged rollout checks to catch configuration errors before impact.",
    ),
    (
        re.compile(r"\bsomeone\s+(?:broke|messed\s+up|screwed\s+up|misconfigured|forgot)\b", re.IGNORECASE),
        "HIGH",
        "A configuration or deploy change reached production without an automated safety gate or canary check.",
    ),
    (
        re.compile(r"\b(?:his|her|their)\s+fault\b|\bdropped\s+the\s+ball\b|\bstupid\s+(?:bug|mistake|change)\b", re.IGNORECASE),
        "MEDIUM",
        "Systemic verification and peer-review checklists did not surface the failure mode prior to deployment.",
    ),
    (
        re.compile(r"\b(?:missed|skipped)\s+the\s+(?:check|review|budget|test|step)\b", re.IGNORECASE),
        "MEDIUM",
        "Manual verification was relied upon instead of an automated CI/CD policy check.",
    ),
)


def _contextualize_rewrite(original_text: str, base_rewrite: str) -> str:
    low = original_text.lower()
    if any(k in low for k in ("pool", "max_connections", "connection", "postgres", "db")):
        return "Missing pre-merge capacity check allowed unvalidated DB pool settings to exceed cluster max_connections in production."
    if any(k in low for k in ("circuit breaker", "retry", "webhook", "backoff", "queue")):
        return "Missing automated config drift policy allowed a service to deploy without its circuit breaker enabled."
    if any(k in low for k in ("flag", "feature", "100%", "canary", "rollout")):
        return "Missing canary rollout policy allowed a global feature flag change to reach 100% of traffic without staged verification."
    if any(k in low for k in ("migration", "schema")):
        return "Missing pre-merge migration gate allowed an unvalidated schema change to reach production."
    return base_rewrite


def scan_blame_language(
    timeline: list[TimelineEvent],
    whys: list[WhyNode],
) -> list[BlameFinding]:
    """Scan timeline messages and Why nodes for blame-centric phrasing."""
    findings: list[BlameFinding] = []
    seen_targets: set[tuple[str, str]] = set()
    counter = 1

    for ev in timeline:
        for pattern, severity, base_rewrite in _BLAME_RULES:
            match = pattern.search(ev.message)
            if not match:
                continue
            key = ("TRANSCRIPT", ev.id)
            if key in seen_targets:
                continue
            seen_targets.add(key)
            findings.append(
                BlameFinding(
                    id=f"BF{counter:02d}",
                    target_type="TRANSCRIPT",
                    target_id=ev.id,
                    original_text=ev.message,
                    matched_phrase=match.group(0).strip(),
                    severity=severity,  # type: ignore[arg-type]
                    suggested_rewrite=_contextualize_rewrite(ev.message, base_rewrite),
                    status="OPEN",
                )
            )
            counter += 1
            break

    for node in whys:
        for pattern, severity, base_rewrite in _BLAME_RULES:
            match = pattern.search(node.statement)
            if not match:
                continue
            key = ("WHY_NODE", node.id)
            if key in seen_targets:
                continue
            seen_targets.add(key)
            findings.append(
                BlameFinding(
                    id=f"BF{counter:02d}",
                    target_type="WHY_NODE",
                    target_id=node.id,
                    original_text=node.statement,
                    matched_phrase=match.group(0).strip(),
                    severity=severity,  # type: ignore[arg-type]
                    suggested_rewrite=_contextualize_rewrite(node.statement, base_rewrite),
                    status="OPEN",
                )
            )
            counter += 1
            break

    return findings


def resolve_blame_finding(
    findings: list[BlameFinding],
    whys: list[WhyNode],
    finding_id: str,
    action: str,
    custom_rewrite: str | None = None,
    note: str | None = None,
) -> tuple[list[BlameFinding], list[WhyNode]]:
    """Apply rewrite, acknowledge, or reopen a blame finding."""
    updated_findings: list[BlameFinding] = []
    updated_whys = [w.model_copy(deep=True) for w in whys]
    found = False

    for finding in findings:
        if finding.id != finding_id:
            updated_findings.append(finding)
            continue
        found = True
        copy = finding.model_copy(deep=True)
        if action == "REWRITE":
            rewrite_text = (custom_rewrite or copy.suggested_rewrite).strip()
            if not rewrite_text:
                rewrite_text = copy.suggested_rewrite
            copy.suggested_rewrite = rewrite_text
            copy.status = "REWRITTEN"
            copy.resolution_note = (note or "Replaced with systemic blameless wording.").strip()
            if copy.target_type == "WHY_NODE":
                for node in updated_whys:
                    if node.id == copy.target_id:
                        node.statement = rewrite_text
        elif action == "ACKNOWLEDGE":
            copy.status = "ACKNOWLEDGED"
            copy.resolution_note = (note or "Quoted source line retained for audit context; report uses systemic wording.").strip()
        elif action == "REOPEN":
            copy.status = "OPEN"
            copy.resolution_note = None
        updated_findings.append(copy)

    if not found:
        raise KeyError(f"Blame finding {finding_id} not found.")
    return updated_findings, updated_whys


def rescan_why_blame_findings(
    existing_findings: list[BlameFinding],
    whys: list[WhyNode],
) -> list[BlameFinding]:
    """Keep transcript findings and rescan Why nodes while preserving matching resolutions."""
    transcript_findings = [f for f in existing_findings if f.target_type == "TRANSCRIPT"]
    prior_why_by_key = {
        (f.target_id, f.original_text): f
        for f in existing_findings
        if f.target_type == "WHY_NODE"
    }

    max_num = 0
    for f in transcript_findings:
        if f.id.startswith("BF") and f.id[2:].isdigit():
            max_num = max(max_num, int(f.id[2:]))

    rescanned_why: list[BlameFinding] = []
    next_num = max_num + 1
    for node in whys:
        for pattern, severity, base_rewrite in _BLAME_RULES:
            match = pattern.search(node.statement)
            if not match:
                continue
            prior = prior_why_by_key.get((node.id, node.statement))
            if prior is not None:
                rescanned_why.append(prior)
            else:
                rescanned_why.append(
                    BlameFinding(
                        id=f"BF{next_num:02d}",
                        target_type="WHY_NODE",
                        target_id=node.id,
                        original_text=node.statement,
                        matched_phrase=match.group(0).strip(),
                        severity=severity,  # type: ignore[arg-type]
                        suggested_rewrite=_contextualize_rewrite(node.statement, base_rewrite),
                        status="OPEN",
                    )
                )
                next_num += 1
            break

    return transcript_findings + rescanned_why


def count_open_blame_findings(findings: list[BlameFinding]) -> int:
    return sum(1 for f in findings if f.status == "OPEN")
