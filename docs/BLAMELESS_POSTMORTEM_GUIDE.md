# Blameless postmortem guide

This guide documents the deterministic rules used by `postmortemgraph` to audit incident reports before publication.

## Reliability metrics

All timestamps are normalized to UTC before computing durations. When a raw line omits a date, the parser inherits the incident date. When a raw line omits a timezone, the parser applies the configured default timezone and records the assumption on the event.

| Metric | Formula | Fallback when milestone is missing |
| --- | --- | --- |
| `MTTD` | `detected_at - trigger_at` (minutes) | Marked unavailable with an explicit note |
| `MTTM` | `mitigated_at - detected_at` (minutes) | Marked unavailable with an explicit note |
| `MTTR` | `resolved_at - trigger_at` (minutes) | Uses `mitigated_at` only if explicitly noted; otherwise unavailable |

Values are computed as rounded integer minutes and never clamped silently without warning. If timestamps invert (for example, `detected_at` precedes `trigger_at`), the parser surfaces a timeline anomaly warning.

## Evidence tags in the 5-Whys tree

Every node in the causal chain carries one of two statuses:

- `EVIDENCE_BACKED`: Linked to at least one concrete timeline event ID from the incident transcript and free of speculative hedging markers.
- `HYPOTHESIS_UNVERIFIED`: Lacks matching timestamped event IDs or uses hedging phrases (`maybe`, `probably`, `likely`, `seems`, `possibly`, `might`, `assumed`, `suspect`).

Before signing off, reviewers can either attach verified event IDs to a hypothesis or remove it from the report.

## Blame-language scanner

The scanner detects phrases that attribute failure to an individual rather than a system condition. Examples:

- Individual omission: `john forgot`, `alex missed`, `engineer failed to`
- Value judgments: `careless`, `negligent`, `sloppy`, `reckless`
- Generic human-error labels: `human mistake`, `human error`, `user error`, `someone broke`

Each finding pairs the original excerpt with a systemic rewrite focused on missing guardrails, automated checks, rollouts, or observability. Approval is blocked while unresolved blame findings remain, unless the reviewer applies the rewrite or records an explicit acknowledgment.

## Action item quality rubric

Every action item uses:

- `category`: `PREVENT`, `DETECT`, or `MITIGATE`
- `title`: Specific deliverable tied to a measurable outcome
- `owner_role`: Team or role responsible for delivery (such as `Database Platform Lead`)
- `priority`: `P0`, `P1`, or `P2`
- `due_days`: `7`, `14`, or `30`

Short or vague titles such as `improve monitoring`, `add alerts`, `be more careful`, or `fix docs` trigger a quality warning so teams replace them with testable work items.

## Export safety

- Markdown exports escape heading injection in user-provided values where needed and render raw log lines inside fenced blocks or inline code.
- CSV exports prefix cells beginning with `=`, `+`, `-`, `@`, tab, or carriage return with a leading single quote to prevent spreadsheet formula injection.
- A4 HTML views render every transcript line as a plain React text node without raw HTML injection.
