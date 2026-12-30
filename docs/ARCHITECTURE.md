# Architecture

`postmortemgraph` turns raw post-incident transcripts (Slack messages, alert notifications, deploy events, and log excerpts) into a structured, review-gated blameless postmortem.

## Pipeline flow

The backend uses a LangGraph `StateGraph` (`postmortemgraph/graph.py`) that processes every incident through six nodes:

1. `parse_timeline`: Extracts timestamps across ISO 8601, UTC clock times, and common named timezones (`EET`, `EEST`, `CET`, `CEST`, `EST`, `EDT`, `PST`, `PDT`, `GMT`, `UTC`). Events are normalized to UTC epochs, sorted chronologically, assigned stable IDs (`E01`, `E02`, ...), and tagged with lifecycle milestones (`TRIGGER`, `DETECTED`, `MITIGATED`, `RESOLVED`).
2. `build_5_whys`: Constructs a five-level causal chain from symptom to systemic root cause. Each node links directly to supporting `Event` IDs (`supporting_event_ids`). Nodes backed by at least one matching event are marked `EVIDENCE_BACKED`. Nodes containing hedging language (`maybe`, `probably`, `likely`, `seems`, `possibly`, `might`) or missing supporting event IDs are marked `HYPOTHESIS_UNVERIFIED`.
3. `verify_and_deblame`: Scans both the raw transcript and generated causal nodes for blame-centric wording targeting individuals. For each match, it produces a concrete systemic rewrite focused on process, automation, or observability gaps.
4. `draft_action_items`: Extracts and validates preventive work across three categories (`PREVENT`, `DETECT`, `MITIGATE`), assigning priority (`P0`, `P1`, `P2`), owner role, due window (`7`, `14`, or `30` days), and a quality warning when a title is too vague (for example, "improve monitoring").
5. `lead_review`: Pauses execution with LangGraph `interrupt()` and sets incident status to `AWAITING_REVIEW`. An engineering lead can attach missing evidence, drop unverified hypotheses, apply or acknowledge blame rewrites, and either approve or reject the draft.
6. `publish_report`: Reached only after explicit lead approval and clean blame-gate resolution. Locks the report status to `APPROVED`, records `reviewer_name` and `approved_at`, and enables A4 print, Markdown, and formula-safe CSV exports.

## Deterministic parity and optional LLM refinement

The entire pipeline executes deterministically without an API key. Timeline normalization, `MTTD`/`MTTM`/`MTTR` math, `5-Whys` evidence linking, blame scanning, and export generation run locally using explicit rules and regular expressions. When `LLM_API_KEY` is configured, the engine can optionally refine prose summaries while keeping strict Pydantic schema validation, timeouts, and automatic fallback to deterministic output if the provider fails or times out.

## Storage layer

`postmortemgraph/storage.py` supports two interchangeable backends:

- **Supabase Postgres**: Activated when `SUPABASE_URL` and `SUPABASE_ANON_KEY` are set. Every request attaches `x-postmortemgraph-workspace-id` so PostgreSQL Row-Level Security isolates data per workspace using `SECURITY INVOKER` functions and an anonymous key.
- **SQLite WAL fallback**: Activated automatically when Supabase environment variables are absent. Uses Write-Ahead Logging, parameterized queries, and matching table semantics for offline development and automated tests.

## Deployment topology

The repository deploys as a hybrid Vercel project:

- `src/` serves the Next.js 15 App Router frontend (`/`, `/actions`, `/report/[id]`).
- `api/index.py` wraps the FastAPI ASGI application for `/api/*` and `/health` routes via `vercel.json` rewrites.
- Local development uses `next.config.ts` rewrites to proxy `/api/*` and `/health` to `http://127.0.0.1:8000`.
