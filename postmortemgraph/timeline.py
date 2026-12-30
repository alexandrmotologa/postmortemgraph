"""Multi-format timestamp parser, UTC normalizer, and MTTD/MTTM/MTTR calculator."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from postmortemgraph.models import EventType, Milestone, ReliabilityMetrics, TimelineEvent

TZ_OFFSETS: dict[str, int] = {
    "UTC": 0,
    "Z": 0,
    "GMT": 0,
    "WET": 0,
    "WEST": 1,
    "CET": 1,
    "CEST": 2,
    "EET": 2,
    "EEST": 3,
    "MSK": 3,
    "IST": 5 * 60 + 30,
    "EST": -5,
    "EDT": -4,
    "CST": -6,
    "CDT": -5,
    "MST": -7,
    "MDT": -6,
    "PST": -8,
    "PDT": -7,
    "AEST": 10,
    "AEDT": 11,
    "JST": 9,
}

# ISO 8601 full timestamp at start of line (optionally wrapped in brackets)
ISO_LINE_RE = re.compile(
    r"^\s*\[?(?P<ts>\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:\s*(?:Z|[+-]\d{2}:?\d{2}|[A-Z]{2,5}))?)\]?\s*[-:]?\s*(?P<rest>.+)$"
)

# Clock time only (HH:MM or HH:MM:SS) with optional timezone
CLOCK_LINE_RE = re.compile(
    r"^\s*\[?(?P<time>\d{1,2}:\d{2}(?::\d{2})?)(?:\s+(?P<tz>[A-Z]{2,5}|UTC[+-]\d{1,2}|[+-]\d{2}:?\d{2}))?\]?\s*[-:]?\s*(?P<rest>.+)$"
)

ACTOR_MESSAGE_RE = re.compile(r"^(?P<actor>@[a-zA-Z0-9_.-]+|[a-zA-Z0-9][a-zA-Z0-9_.-]{1,30}):\s+(?P<msg>.+)$")
ACTION_LINE_RE = re.compile(r"^\s*(?:ACTION|TODO|FOLLOW[- ]?UP)\s*:\s*(.+)$", re.IGNORECASE)


def is_valid_timezone(name: str | None) -> bool:
    """Return True if name is a supported abbreviation, offset, or IANA zone."""
    if not name:
        return False
    cleaned = name.strip().upper()
    if cleaned in TZ_OFFSETS:
        return True
    offset_match = re.match(r"^(?:UTC)?([+-])(\d{1,2})(?::?(\d{2}))?$", cleaned)
    if offset_match:
        hours = int(offset_match.group(2))
        minutes = int(offset_match.group(3) or "0")
        return hours <= 14 and minutes < 60
    try:
        ZoneInfo(name.strip())
        return True
    except ZoneInfoNotFoundError:
        return False


def resolve_tz(name: str | None) -> tuple[tzinfo, str]:
    """Resolve a timezone abbreviation, offset, or IANA name into tzinfo."""
    if not name:
        return UTC, "UTC"
    cleaned = name.strip().upper()
    if cleaned in TZ_OFFSETS:
        offset_val = TZ_OFFSETS[cleaned]
        if cleaned == "IST":
            return timezone(timedelta(minutes=offset_val)), cleaned
        return timezone(timedelta(hours=offset_val)), cleaned

    # Match +02:00 / -0500 / UTC+2
    offset_match = re.match(r"^(?:UTC)?([+-])(\d{1,2})(?::?(\d{2}))?$", cleaned)
    if offset_match:
        sign = 1 if offset_match.group(1) == "+" else -1
        hours = int(offset_match.group(2))
        minutes = int(offset_match.group(3) or "0")
        if hours <= 14 and minutes < 60:
            label = f"{offset_match.group(1)}{hours:02d}:{minutes:02d}"
            return timezone(timedelta(hours=sign * hours, minutes=sign * minutes)), label

    try:
        zi = ZoneInfo(name.strip())
        return zi, name.strip()
    except ZoneInfoNotFoundError:
        return UTC, "UTC"


def _parse_iso_timestamp(ts_raw: str, default_tz: str) -> tuple[datetime, str, bool]:
    normalized = ts_raw.strip()
    tz_part: str | None = None
    tz_assumed = False

    # Check trailing named timezone (e.g. "2026-12-28 12:06 UTC")
    trailing_tz = re.match(r"^(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?)\s+([A-Z]{2,5})$", normalized)
    if trailing_tz:
        normalized = trailing_tz.group(1)
        tz_part = trailing_tz.group(2)

    iso_candidate = normalized.replace(" ", "T")
    if iso_candidate.endswith("Z"):
        iso_candidate = iso_candidate[:-1] + "+00:00"
        tz_label = "UTC"
        dt = datetime.fromisoformat(iso_candidate)
        return dt.astimezone(UTC), tz_label, False

    dt = datetime.fromisoformat(iso_candidate)
    if dt.tzinfo is not None:
        offset = dt.utcoffset() or timedelta(0)
        if offset == timedelta(0):
            return dt.astimezone(UTC), "UTC", False
        total_minutes = int(offset.total_seconds() // 60)
        sign = "+" if total_minutes >= 0 else "-"
        hh, mm = divmod(abs(total_minutes), 60)
        return dt.astimezone(UTC), f"{sign}{hh:02d}:{mm:02d}", False

    if tz_part:
        tz_info, label = resolve_tz(tz_part)
        return dt.replace(tzinfo=tz_info).astimezone(UTC), label, False

    tz_info, label = resolve_tz(default_tz)
    tz_assumed = True
    return dt.replace(tzinfo=tz_info).astimezone(UTC), label, tz_assumed


def _parse_clock_timestamp(
    time_raw: str,
    tz_raw: str | None,
    incident_date: str,
    default_tz: str,
) -> tuple[datetime, str, bool]:
    parts = [int(p) for p in time_raw.split(":")]
    hour = parts[0]
    minute = parts[1]
    second = parts[2] if len(parts) > 2 else 0
    if hour > 23 or minute > 59 or second > 59:
        raise ValueError("Invalid clock time")
    base_date = date.fromisoformat(incident_date)
    t = time(hour=hour, minute=minute, second=second)
    tz_assumed = tz_raw is None
    tz_info, label = resolve_tz(tz_raw or default_tz)
    local_dt = datetime.combine(base_date, t, tzinfo=tz_info)
    return local_dt.astimezone(UTC), label, tz_assumed


def _classify_event_type(actor: str, message: str) -> EventType:
    actor_l = actor.lower()
    msg_l = message.lower()

    if any(tok in msg_l for tok in ("resolved", "recovered", "all clear", "slo burn alerts cleared", "back to normal", "0.0%")):
        return "RECOVERY"
    if any(tok in msg_l for tok in ("mitigated", "rolled back", "rollback", "reverted", "rate cap", "switched retry", "disabled flag", "mitigation")):
        return "MITIGATION"
    if "alert" in actor_l or "firing" in msg_l or "pagerduty" in actor_l or "opsgenie" in actor_l:
        return "ALERT"
    if "deploy" in actor_l or "flags-bot" in actor_l or any(tok in msg_l for tok in ("deployed ", "enabled ", "released ", "promoted ")):
        return "DEPLOY"
    if any(tok in msg_l for tok in ("error ", "exception", "timeout", "504", "502", "500", "typeerror", "panic", "fatal", "oom")) and not actor.startswith("@"):
        return "LOG"
    return "CHAT"


def _assign_milestones(events: list[TimelineEvent]) -> list[str]:
    warnings: list[str] = []
    if not events:
        return ["No timestamped events were found in the transcript."]

    trigger_idx: int | None = None
    for idx, ev in enumerate(events):
        msg_l = ev.message.lower()
        if ev.event_type == "DEPLOY" or any(
            k in msg_l for k in ("upstream", "timeout spike", "started returning", "pool_max", "enabled ", "deployed ", "trigger")
        ):
            trigger_idx = idx
            break
    if trigger_idx is None:
        trigger_idx = 0
    events[trigger_idx].milestone = "TRIGGER"

    detected_idx: int | None = None
    for idx, ev in enumerate(events):
        if idx < trigger_idx:
            continue
        msg_l = ev.message.lower()
        if ev.event_type == "ALERT" or "firing" in msg_l or "alert:" in msg_l:
            detected_idx = idx
            break
    if detected_idx is None:
        for idx, ev in enumerate(events):
            if idx > trigger_idx and ev.event_type == "LOG":
                detected_idx = idx
                break
    if detected_idx is not None and events[detected_idx].milestone is None:
        events[detected_idx].milestone = "DETECTED"
    elif detected_idx is None:
        warnings.append("Missing explicit DETECTED milestone (alert or firing event). MTTD could not be calculated.")

    # Prefer explicit "MITIGATED" message, otherwise first rollback/revert mitigation action
    mitigated_idx: int | None = None
    for idx, ev in enumerate(events):
        if idx < (detected_idx if detected_idx is not None else trigger_idx):
            continue
        if "mitigated" in ev.message.lower():
            mitigated_idx = idx
            break
    if mitigated_idx is None:
        for idx, ev in enumerate(events):
            if idx <= (detected_idx if detected_idx is not None else trigger_idx):
                continue
            if ev.event_type == "MITIGATION":
                mitigated_idx = idx
                break
    if mitigated_idx is not None and events[mitigated_idx].milestone is None:
        events[mitigated_idx].milestone = "MITIGATED"
    elif mitigated_idx is None:
        warnings.append("Missing explicit MITIGATED milestone (rollback, revert, or mitigated alert). MTTM could not be calculated.")

    resolved_idx: int | None = None
    for idx in range(len(events) - 1, -1, -1):
        if events[idx].event_type == "RECOVERY" or "resolved" in events[idx].message.lower():
            resolved_idx = idx
            break
    if resolved_idx is not None:
        if events[resolved_idx].milestone is None:
            events[resolved_idx].milestone = "RESOLVED"
    else:
        warnings.append("Missing explicit RESOLVED milestone. MTTR could not be calculated.")

    return warnings


def _diff_minutes(start: TimelineEvent | None, end: TimelineEvent | None) -> tuple[int | None, str | None]:
    if not start or not end:
        return None, None
    delta_sec = end.epoch_seconds - start.epoch_seconds
    if delta_sec < 0:
        return None, f"Timestamp anomaly: {end.milestone} ({end.timestamp_utc}) precedes {start.milestone} ({start.timestamp_utc})."
    return round(delta_sec / 60), None


def parse_timeline(
    raw_transcript: str,
    incident_date: str,
    default_timezone: str = "UTC",
) -> tuple[list[TimelineEvent], ReliabilityMetrics]:
    """Parse raw transcript lines, normalize timestamps to UTC, and compute metrics."""
    parsed_events: list[TimelineEvent] = []
    warnings: list[str] = []
    skipped_lines = 0

    if not is_valid_timezone(default_timezone):
        warnings.append(f"Unrecognized default timezone '{default_timezone}'; fell back to UTC.")
        default_timezone = "UTC"

    for line_no, raw_line in enumerate(raw_transcript.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        if ACTION_LINE_RE.match(stripped):
            continue

        utc_dt: datetime | None = None
        orig_ts = ""
        src_tz = default_timezone
        tz_assumed = False
        date_inherited = False
        rest = ""

        iso_match = ISO_LINE_RE.match(stripped)
        if iso_match:
            orig_ts = iso_match.group("ts")
            rest = iso_match.group("rest").strip()
            try:
                utc_dt, src_tz, tz_assumed = _parse_iso_timestamp(orig_ts, default_timezone)
            except ValueError:
                skipped_lines += 1
                continue
        else:
            clock_match = CLOCK_LINE_RE.match(stripped)
            if clock_match:
                time_part = clock_match.group("time")
                tz_part = clock_match.group("tz")
                orig_ts = f"{time_part} {tz_part}".strip() if tz_part else time_part
                rest = clock_match.group("rest").strip()
                date_inherited = True
                try:
                    utc_dt, src_tz, tz_assumed = _parse_clock_timestamp(
                        time_part, tz_part, incident_date, default_timezone
                    )
                except ValueError:
                    skipped_lines += 1
                    continue
            else:
                skipped_lines += 1
                continue

        if utc_dt is None or not rest:
            continue

        actor = "system"
        message = rest
        actor_match = ACTOR_MESSAGE_RE.match(rest)
        if actor_match:
            actor = actor_match.group("actor")
            message = actor_match.group("msg").strip()

        event_type = _classify_event_type(actor, message)
        parsed_events.append(
            TimelineEvent(
                id="PENDING",
                raw_line=stripped,
                line_number=line_no,
                timestamp_utc=utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                epoch_seconds=utc_dt.timestamp(),
                original_timestamp=orig_ts,
                source_timezone=src_tz,
                tz_assumed=tz_assumed,
                date_inherited=date_inherited,
                actor=actor,
                message=message,
                event_type=event_type,
                milestone=None,
            )
        )

    parsed_events.sort(key=lambda ev: (ev.epoch_seconds, ev.line_number))
    for idx, ev in enumerate(parsed_events, start=1):
        ev.id = f"E{idx:02d}"

    milestone_warnings = _assign_milestones(parsed_events)
    warnings.extend(milestone_warnings)

    assumed_tz_count = sum(1 for ev in parsed_events if ev.tz_assumed)
    if assumed_tz_count > 0:
        warnings.append(
            f"{assumed_tz_count} event(s) omitted a timezone offset and defaulted to {default_timezone}."
        )
    if skipped_lines > 0:
        warnings.append(f"{skipped_lines} non-timestamped line(s) were excluded from the UTC timeline.")

    by_milestone: dict[Milestone, TimelineEvent] = {}
    for ev in parsed_events:
        if ev.milestone and ev.milestone not in by_milestone:
            by_milestone[ev.milestone] = ev

    trigger_ev = by_milestone.get("TRIGGER")
    detected_ev = by_milestone.get("DETECTED")
    mitigated_ev = by_milestone.get("MITIGATED")
    resolved_ev = by_milestone.get("RESOLVED")

    mttd, err_mttd = _diff_minutes(trigger_ev, detected_ev)
    mttm, err_mttm = _diff_minutes(detected_ev, mitigated_ev)
    mttr, err_mttr = _diff_minutes(trigger_ev, resolved_ev)

    for err in (err_mttd, err_mttm, err_mttr):
        if err:
            warnings.append(err)

    metrics = ReliabilityMetrics(
        trigger_at=trigger_ev.timestamp_utc if trigger_ev else None,
        detected_at=detected_ev.timestamp_utc if detected_ev else None,
        mitigated_at=mitigated_ev.timestamp_utc if mitigated_ev else None,
        resolved_at=resolved_ev.timestamp_utc if resolved_ev else None,
        mttd_minutes=mttd,
        mttm_minutes=mttm,
        mttr_minutes=mttr,
        total_events=len(parsed_events),
        assumed_tz_count=assumed_tz_count,
        warnings=warnings,
    )
    return parsed_events, metrics
