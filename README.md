<p align="center">
  <img src="docs/images/logo.png?raw=true" alt="postmortemgraph Logo" width="130" style="border-radius: 24px;" />
</p>

<h1 align="center">postmortemgraph</h1>

<p align="center">
  <a href="https://postmortemgraph.vercel.app"><img src="https://img.shields.io/badge/Live_Demo-Vercel-1C1B19?style=flat-square&logo=vercel" alt="Live Demo" /></a>
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/FastAPI-LangGraph-15803D?style=flat-square" alt="FastAPI and LangGraph" />
  <img src="https://img.shields.io/badge/Next.js-15-000000?style=flat-square&logo=next.js" alt="Next.js 15" />
  <img src="https://img.shields.io/badge/License-MIT-57534E?style=flat-square" alt="MIT License" />
</p>

Evidence-grounded blameless postmortem and `5-Whys` root-cause tree agent built with Python 3.12, FastAPI, LangGraph, PostgreSQL, and Next.js.

`postmortemgraph` takes raw post-incident transcripts (Slack excerpts, monitoring alerts, deploy notices, and log lines), normalizes mixed timezones to UTC, computes `MTTD`, `MTTM`, and `MTTR`, links every `5-Whys` causal claim to timestamped evidence, flags unproven hypotheses and blame-centric wording with systemic rewrites, pauses at an engineering lead sign-off gate, and exports clean A4 print reports, Markdown, and formula-safe CSV action lists.

Live application: [postmortemgraph.vercel.app](https://postmortemgraph.vercel.app)

## Demo

<p align="center">
  <img src="docs/images/postmortemgraph_demo.gif" alt="postmortemgraph live workflow demo" width="900" />
</p>

## Screenshots

| Incident intake | Normalized UTC timeline |
| --- | --- |
| ![Incident intake](docs/images/studio_intake.png) | ![Normalized UTC timeline](docs/images/studio_timeline.png) |

| Interactive 5-Whys causal tree | Blameless language review |
| --- | --- |
| ![5-Whys causal tree](docs/images/five_whys_tree.png) | ![Blameless language review](docs/images/blameless_signoff.png) |

| Preventive action tracker | Printable A4 report |
| --- | --- |
| ![Preventive action tracker](docs/images/actions_tracker.png) | ![Printable A4 report](docs/images/a4_report.png) |

## Ecosystem positioning

`postmortemgraph` runs after an incident ends. It has no functional overlap with these companion public repositories:

| Repository | Scope | Boundary vs `postmortemgraph` |
| --- | --- | --- |
| [incidentpilot](https://github.com/alexandrmotologa/incidentpilot) | Go on-call war-room correlating live logs, traces, and git during an outage | Active incident response; does not produce post-incident blameless reports or `5-Whys` trees |
| [auditforge](https://github.com/alexandrmotologa/auditforge) | Immutable Blake3 Merkle DAG compliance log daemon | Tamper-evident storage layer; not an incident timeline or RCA tool |
| [sop2flow](https://github.com/alexandrmotologa/sop2flow) | Compiles Markdown SOPs into FlowIR and n8n JSON | Forward runbook compiler; does not analyze raw incident transcripts |
| [scoutgraph](https://github.com/alexandrmotologa/scoutgraph) | Parallel deep-research agent harness using `Send()` fan-out | Research synthesis over dossiers; not focused on outage timelines or MTTR math |

## Features

- Multi-format UTC timeline normalizer supporting ISO 8601, bare clock times with inherited incident date, and named timezones (`EET`, `EEST`, `CET`, `CEST`, `EST`, `EDT`, `PST`, `PDT`, `GMT`, `UTC`, plus IANA names and explicit offsets).
- Strict validation for `default_timezone` on the API (`400` on invalid values) and explicit warnings for missing milestones or assumed offsets.
- Exact integer-minute `MTTD`, `MTTM`, and `MTTR` calculation from normalized UTC epochs.
- Evidence-linked `5-Whys` causal tree built with a LangGraph `StateGraph` that distinguishes `EVIDENCE_BACKED` nodes from amber `HYPOTHESIS_UNVERIFIED` claims.
- Blameless language scanner that flags individual blame phrasing and proposes systemic rewrites, rescanning edited `Why` nodes so approval stays blocked (`409`) until every open finding is resolved or acknowledged.
- Structured action item tracker (`PREVENT`, `DETECT`, `MITIGATE`) with priority (`P0`/`P1`/`P2`), due windows, vagueness warnings, responsive mobile cards below `1024px`, and formula-safe CSV export.
- Human-in-the-loop Engineering Lead Approval Gate backed by LangGraph `interrupt()` checkpoints with memory cleanup on completion or deletion.
- Warm editorial light theme formatted with `Source Serif 4`, `Inter`, and `JetBrains Mono`, plus clean `@media print` A4 rules on `/report/[id]`.
- Deterministic parity: the full pipeline runs without any external LLM key, with optional OpenAI-compatible prose refinement when configured.

## Stack

- Backend: Python 3.12, FastAPI, LangGraph (`>=1.0.10`), Pydantic v2, httpx
- Persistence: Supabase Postgres (anonymous key with workspace-scoped RLS and `SECURITY INVOKER` functions) with automatic SQLite WAL local fallback
- Frontend: Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS 4
- Deployment: Vercel hybrid routing (`vercel.json` + `api/index.py`)

## Local setup

1. Copy `.env.example` to `.env` and adjust values if needed. Leave `SUPABASE_URL` and `SUPABASE_ANON_KEY` empty to use the local SQLite WAL fallback.
2. Create a Python virtual environment and install backend dependencies:

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt pytest ruff
```

On Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt pytest ruff
```

3. Install frontend dependencies:

```bash
npm install
```

4. Run the FastAPI backend on port 8000 and Next.js on port 3000:

```bash
uvicorn postmortemgraph.server:app --reload --port 8000
npm run dev
```

Open `http://localhost:3000`.

## API overview

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Readiness check with storage backend and LLM mode |
| `GET` | `/api/seeds` | Returns 3 realistic sample incident transcripts |
| `GET` | `/api/incidents` | Lists workspace incidents (paginated) |
| `POST` | `/api/incidents/analyze` | Runs the LangGraph pipeline and pauses at `AWAITING_REVIEW` |
| `POST` | `/api/incidents/analyze/stream` | Streams LangGraph node progress over Server-Sent Events |
| `GET` | `/api/incidents/{id}` | Returns full incident timeline, metrics, `5-Whys`, blame findings, and actions |
| `PATCH` | `/api/incidents/{id}/whys` | Attaches evidence event IDs, updates wording (rescanning blame language), or removes a hypothesis |
| `PATCH` | `/api/incidents/{id}/blame` | Applies a systemic rewrite or explicitly acknowledges a blame warning |
| `POST` | `/api/incidents/{id}/review` | Approves or rejects the incident report at the lead sign-off gate |
| `PATCH` | `/api/incidents/{id}/actions/{action_id}` | Updates action item status, title, owner role, priority, or due days |
| `DELETE` | `/api/incidents/{id}` | Deletes an incident inside the active workspace |
| `GET` | `/api/actions` | Lists and filters action items across workspace incidents with truncation metadata |
| `GET` | `/api/actions/export.csv` | Downloads a formula-safe CSV of action items |
| `GET` | `/api/incidents/{id}/export.md` | Downloads the Markdown postmortem report |

## Verification

```bash
ruff check postmortemgraph api tests
pytest
npm run typecheck
npm run lint
npm run build
```

## Documentation

See [docs/INDEX.md](docs/INDEX.md) for architecture details, postmortem rules, and the SQL schema.

## License

MIT. See [LICENSE](LICENSE).
