"""Optional OpenAI-compatible summary refinement with strict fallback."""

from __future__ import annotations

import logging
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field

from postmortemgraph.config import Settings
from postmortemgraph.models import ReliabilityMetrics, WhyNode

logger = logging.getLogger("postmortemgraph.llm")


class _RefinedSummarySchema(BaseModel):
    summary: str = Field(min_length=20, max_length=600)


def build_deterministic_summary(
    title: str,
    service_name: str,
    metrics: ReliabilityMetrics,
    whys: list[WhyNode],
) -> str:
    parts = [f"{service_name} experienced an incident titled '{title}'."]
    metric_bits: list[str] = []
    if metrics.mttd_minutes is not None:
        metric_bits.append(f"MTTD {metrics.mttd_minutes}m")
    if metrics.mttm_minutes is not None:
        metric_bits.append(f"MTTM {metrics.mttm_minutes}m")
    if metrics.mttr_minutes is not None:
        metric_bits.append(f"MTTR {metrics.mttr_minutes}m")
    if metric_bits:
        parts.append("Reliability timing: " + ", ".join(metric_bits) + ".")
    root_node = next((w for w in reversed(whys) if w.evidence_status == "EVIDENCE_BACKED"), None)
    if root_node:
        parts.append(f"Evidence-backed cause: {root_node.statement}")
    return " ".join(parts)


def _is_safe_https_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme == "https" and bool(parsed.hostname) and parsed.hostname not in {"localhost", "127.0.0.1", "0.0.0.0"}


def maybe_refine_summary(
    settings: Settings,
    title: str,
    service_name: str,
    metrics: ReliabilityMetrics,
    whys: list[WhyNode],
) -> tuple[str, str]:
    """Return (summary, llm_mode). Never raises when the optional LLM fails."""
    fallback = build_deterministic_summary(title, service_name, metrics, whys)
    if not settings.llm_enabled or not _is_safe_https_url(settings.llm_base_url):
        return fallback, "deterministic"

    prompt = (
        "Write a neutral, blameless two-sentence postmortem summary based only on the facts below. "
        "Do not speculate or use em dashes.\n"
        f"Title: {title}\n"
        f"Service: {service_name}\n"
        f"MTTD: {metrics.mttd_minutes}m, MTTM: {metrics.mttm_minutes}m, MTTR: {metrics.mttr_minutes}m\n"
        f"Causal chain: {' | '.join(w.statement for w in whys[:6])}"
    )

    payload = {
        "model": settings.llm_model,
        "messages": [
            {"role": "system", "content": "You summarize SRE postmortems objectively."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "max_tokens": 220,
    }
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }

    for attempt in range(2):
        try:
            with httpx.Client(timeout=8.0) as client:
                resp = client.post(f"{settings.llm_base_url}/chat/completions", json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            text = str(data["choices"][0]["message"]["content"]).strip()
            validated = _RefinedSummarySchema(summary=text.replace("\u2014", ", ").replace("\u2013", "-"))
            return validated.summary, "llm"
        except Exception as exc:
            if attempt == 0:
                continue
            logger.warning("LLM summary refinement fell back to deterministic mode: %s", type(exc).__name__)
    return fallback, "deterministic_fallback"
