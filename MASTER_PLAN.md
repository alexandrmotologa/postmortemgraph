# `postmortemgraph`: Architecture, Engineering and Vercel Deployment Master Plan

> Evidence-Grounded Blameless Postmortem & `5-Whys` Root-Cause Tree Agent built with Python 3.12, FastAPI, LangGraph, PostgreSQL, and Next.js.
> Target Positioning: AI Engineer, SRE / Platform Automation Architect, Full-Stack Python + Next.js Developer.
> Ecosystem Synergy: Takes over **after an outage ends**, turning messy incident Slack threads, alerts, and logs into a chronologically verified timeline, an evidence-backed **`5-Whys` causal tree** (pruning unverified speculation), owned preventive action items, and a sign-off-gated **A4 Blameless Postmortem Report**.

---

## 1. Executive Summary and Strategic Positioning

### 1.1 Real-World Engineering Problem
After every production outage, engineering teams burn 2 to 4 hours writing postmortem docs that frequently fail to prevent recurrence:
1. **Fragmented Timelines:** Timestamps sit scattered across UTC/local logs, Slack messages, alert emails, and deploy notices. People forget the true sequence of detection -> mitigation -> recovery.
2. **Speculative Root Causes & Blame Language:** Postmortems jump to unproven guesses (*"probably someone misconfigured the DB"*) or blame individuals instead of linking every causal claim directly to timestamped log/message evidence.
3. **Vague Action Items:** Outcomes like *"Improve monitoring"* have no owner, no concrete acceptance criteria, no priority, and never get completed.

### 1.2 Ecosystem Positioning Across Related Public Repositories (`0% Overlap`)

| Companion Project | Primary Responsibility | Clear Boundary vs `postmortemgraph` |
| --- | --- | --- |
| [incidentpilot](https://github.com/alexandrmotologa/incidentpilot) | Go single-binary live on-call SRE war-room correlating runtime logs/traces/git during an active outage | Real-time *during-incident* responder; does not synthesize *post-incident* blameless reports, `5-Whys` evidence trees, or preventive action trackers |
| [auditforge](https://github.com/alexandrmotologa/auditforge) | Immutable Blake3 Merkle DAG compliance log daemon | Low-level log integrity storage; unrelated to incident timeline reconstruction or `5-Whys` root-cause analysis |
| [sop2flow](https://github.com/alexandrmotologa/sop2flow) | Compiles Markdown SOPs into executable FlowIR / n8n JSON | Forward runbook compiler; does not analyze raw incident chat/log transcripts into postmortem documents |
| [scoutgraph](https://github.com/alexandrmotologa/scoutgraph) | Parallel deep-research agent harness with `Send()` fan-out over knowledge docs | Multi-angle research synthesis; unrelated to timestamped incident timelines, MTTR math, or blameless `5-Whys` trees |
| `postmortemgraph` (this project) | **LangGraph Post-Incident `5-Whys` & Blameless Postmortem Agent** reconstructing normalized UTC timelines, computing exact `MTTD`/`MTTR`, building an **evidence-linked `5-Whys` causal graph** (flagging unproven leaps and blame phrasing), gating publication via **Engineering Lead Sign-Off**, and exporting clean A4/Markdown postmortems | Dedicated evidence-backed postmortem studio |

### 1.3 Portfolio and GitHub Positioning
- **GitHub Metadata Coupling (13 Topics across 4 Dimensions):**
  - *Primary Domain*: `postmortem`, `root-cause-analysis`, `sre-automation`, `langgraph`
  - *Protocols / Formats*: `markdown`, `json-schema`, `postgresql`, `server-sent-events`
  - *Engineering Patterns*: `five-whys`, `timeline-reconstruction`, `blameless-culture`, `human-in-the-loop`
  - *Stack / Category*: `python`, `fastapi`, `nextjs`
- **90-Second Demo Hook:** Paste a chaotic incident Slack transcript + deploy/error snippets (or load *`Checkout 504 Cascade After Connection Pool Exhaustion`*). Watch the **LangGraph Pipeline** normalize timestamps to UTC, compute exact **`MTTD = 4m`, `MTTR = 38m`**, draw the **5-Whys Causal Tree** (highlighting one unproven guess in amber **`UNVERIFIED HYPOTHESIS`** and rewriting one blame sentence into **blameless system phrasing**), pause at **`Engineering Lead Approval Gate`**, and export a crisp **A4 Printable / Markdown Blameless Postmortem**.

---

## 2. System Architecture

```text
+-----------------------------------------------------------------------+
|     Next.js Warm Editorial Incident Report Studio (src/app/)          |
|  Transcript Intake -> UTC Timeline -> 5-Whys Tree -> A4 Sign-Off Doc  |
+-----------------------------------------------------------------------+
                                   |
                   REST + Server-Sent Events (/api/*)
                                   v
+-----------------------------------------------------------------------+
|       Python 3.12 FastAPI + LangGraph Postmortem Engine               |
|                                                                       |
|  [START] -> [parse_timeline]  (normalizes TZ -> UTC, sorts events)    |
|                   |           (computes TTD, TTM, TTR / MTTR mins)    |
|                   v                                                   |
|            [build_5_whys]     (causal chain linked to event IDs)      |
|                   |                                                   |
|                   v                                                   |
|          [verify_and_deblame] (flags unverified leaps + blame terms)  |
|                   |                                                   |
|                   v                                                   |
|          [draft_action_items] (Prevent / Detect / Mitigate + owner)   |
|                   |                                                   |
|                   v                                                   |
|         [HITL lead_review]    (pause via interrupt() until approved)  |
|                   |                                                   |
|                   v                                                   |
|           [publish_report]    (locks snapshot + A4/MD/JSON export)    |
+-----------------------------------------------------------------------+
                                   |
                                   v
+-----------------------------------------------------------------------+
|   Supabase Postgres (postmortemgraph_* reports, events & action log)  |
|   + SQLite WAL local fallback when offline                            |
+-----------------------------------------------------------------------+
```

---

## 3. Algorithmic, Timeline & Evidence Specifications

### 3.1 Timeline Normalization & Exact Reliability Metrics
Parses mixed raw lines (`[14:02 EET] @alex: API errors spiking`, `2026-12-28T12:06:00Z ALERT: p95 > 5s`, `12:40 UTC deploy rollback complete`) into structured `TimelineEvent` records sorted chronologically in UTC:
- Identifies lifecycle milestones (`TRIGGER`, `DETECTED`, `MITIGATED`, `RESOLVED`).
- Calculates exact integer-minute reliability metrics:
  - **`MTTD` (Time to Detect):** `detected_at - trigger_at`
  - **`MTTM` (Time to Mitigate):** `mitigated_at - detected_at`
  - **`MTTR` (Total Recovery Duration):** `resolved_at - trigger_at`
- Flags missing/ambiguous timestamps (`timezone` assumption shown transparently).

### 3.2 Evidence-Linked `5-Whys` Causal Tree
Constructs a directed causal chain (`Symptom -> Why 1 -> Why 2 -> Why 3 -> Why 4 -> Root System Cause`):
- Every node requires `supporting_event_ids: list[str]` + confidence tag:
  - **`EVIDENCE_BACKED`:** linked directly to `>= 1` timestamped log/metric/deploy event in the transcript.
  - **`HYPOTHESIS_UNVERIFIED`:** causal claim containing hedging (`maybe`, `probably`, `likely`, `seems`) or lacking matching event evidence (flagged amber; reviewers must attach evidence or delete before publication).
- **Blameless Language Scanner:** Detects blame-centric phrasing targeting individuals (`"John forgot"`, `"careless engineer"`, `"human mistake"`, `"someone broke"`) and proposes objective **systemic rewrites** (*"Missing pre-merge migration check allowed unvalidated pool setting to reach production"*).

### 3.3 Action Item Quality Rubric (`Prevent / Detect / Mitigate`)
Each proposed action item enforces strict structure:
- `category`: `PREVENT | DETECT | MITIGATE`
- `title`: concrete engineering task (rejects vague stubs like `"improve monitoring"` with explicit warning)
- `owner_role` (never blaming, assigned forward-looking)
- `priority`: `P0 | P1 | P2`
- `due_days` (`7 / 14 / 30`)

### 3.4 Storage Schema (`postmortemgraph_*` & SQLite Fallback)
- `postmortemgraph_incidents` (`id`, `workspace_id`, `title`, `severity`, `service_name`, `status`, `raw_transcript`, `metrics_json jsonb`, `timeline_json jsonb`, `whys_json jsonb`, `blame_findings jsonb`, `action_items jsonb`, `reviewer_name`, `approved_at`, `created_at`)
- `postmortemgraph_rate_limits` + RPC `postmortemgraph_consume_rate_limit`

### 3.5 Edge Cases & Security Guardrails
1. **Unordered / Mixed Timezones:** Events pasted out of order are sorted strictly by resolved UTC epoch; missing dates inherit the incident date cleanly.
2. **Input Bounds & XSS Safety:** Raw transcript capped at `25,000` chars; all log/Slack lines rendered as plain React text nodes (no `dangerouslySetInnerHTML`).
3. **Blame-Gate Check:** Publishing rejects finalized status if `blame_findings` contain unaddressed warnings unless the reviewer explicitly rewrites or acknowledges them.
4. **Deterministic Parity:** Full timeline extraction, `MTTD`/`MTTR` math, `5-Whys` evidence linking, blame scanner, and Markdown/A4 generation run 100% deterministically with zero paid LLM key; optional LLM refines prose and causal phrasing.

---

## 4. Core Workflows and UI Routes

1. **`/` (Incident Intake & Evidence-Backed `5-Whys` Studio):**
   - Load 1 of 3 realistic engineering incidents (`Postgres Pool Exhaustion`, `Webhook Retry Storm`, `Bad Feature Flag Rollout`) or paste your own Slack/log excerpt.
   - Live LangGraph pipeline bar streaming steps over SSE -> **UTC Timeline Strip** with `MTTD` / `MTTM` / `MTTR` cards -> Interactive **`5-Whys` Causal Tree** (click any Why node to highlight its backing log line) -> **Blameless Rewrite Alert** -> **`Engineering Lead Approval Gate`**.
2. **`/actions` (Preventive Action Tracker & Quality Audit):**
   - Filter action items by `PREVENT`, `DETECT`, `MITIGATE` and priority (`P0/P1/P2`), toggle completion status, edit owners/deadlines, and export CSV (formula-safe).
3. **`/report/[id]` (Printable A4 Blameless Postmortem & Export):**
   - Clean, executive-ready A4 layout formatted for stakeholder distribution, with one-click **Print / Save PDF** and **Copy Markdown (`.md`)**.

---

## 5. UX, Visual Design Identity and Technical Stack

### 5.1 Distinct Visual Identity (Editorial Engineering Reliability Paper)
- **Genre & Palette:** *Calm Technical Publication Light Theme* on Warm Paper (`#FBFBF9`), Crisp Card (`#FFFFFF`), Fine Rule (`#E6E4DD`), Deep Charcoal Ink (`#1C1B19`), Secondary Stone (`#57534E`), Incident Terracotta (`#C2410C`), Evidence Verified Pine (`#15803D`), Hypothesis Amber (`#B45309`), Blameless Slate Blue (`#1E40AF`).
- **Typography:** `Source Serif 4` for postmortem titles and executive summaries, `Inter` for action items and controls, `JetBrains Mono` (`tabular-nums`) for UTC timestamps, `MTTD`/`MTTR` figures, and log excerpts.
- **Anti-Slop Floor:** Zero gradients, zero cluttered badges, `white-space: nowrap; flex-shrink: 0` on all buttons/tabs/pills, WCAG 2.1 AA contrast, `@media print` clean A4 rules.
- **Distinct Home (`/`) Layout:** **Chronological UTC Timeline Ribbon above a Vertical Interactive `5-Whys` Causal Tree**.

### 5.2 Stack & Vercel Deployment
- **Frontend:** Next.js 15+ (App Router), React 19, TypeScript, Tailwind CSS (`src/`).
- **Backend:** Python 3.12 FastAPI + LangGraph + Pydantic v2 + Supabase Postgres + SQLite WAL fallback (`postmortemgraph/`, `api/index.py`).
- **Vercel Hybrid Routing:** `vercel.json` + `next.config.ts` dev rewrite.

---

## 6. Directory Structure

```text
postmortemgraph/
├── api/
│   └── index.py                             # Vercel Python FastAPI ASGI entrypoint
├── postmortemgraph/
│   ├── __init__.py
│   ├── config.py                            # Limits, default TZ, env vars
│   ├── timeline.py                          # Multi-format timestamp parser, UTC sorter, MTTD/MTTR math
│   ├── whys.py                              # Evidence-linked 5-Whys tree builder & hypothesis detector
│   ├── blameless.py                         # Blame-language scanner & systemic rewrite engine
│   ├── actions.py                           # Action item extractor & specificity validator
│   ├── graph.py                             # LangGraph StateGraph + interrupt() lead sign-off
│   ├── exporters.py                         # Markdown report & formula-safe CSV exports
│   ├── storage.py                           # Supabase Postgres + SQLite WAL persistence
│   ├── seed.py                              # 3 realistic SRE incident transcripts
│   └── server.py                            # FastAPI REST + SSE routes
├── src/
│   ├── app/                                 # /, /actions, /report/[id] + globals.css + layout.tsx
│   ├── components/                          # TimelineRibbon, FiveWhysTree, BlamelessBanner, SignOffGate, NavBar
│   └── lib/                                 # Typed API + SSE client, print/download helpers
├── docs/
│   ├── ARCHITECTURE.md
│   ├── BLAMELESS_POSTMORTEM_GUIDE.md
│   ├── supabase_schema.sql
│   └── images/
├── tests/                                   # pytest suite (timestamps, MTTR, 5-Whys, blame scanner, API)
├── pyproject.toml
├── requirements.txt
├── package.json
├── next.config.ts
├── vercel.json
├── .env.example
├── LICENSE
├── README.md
└── MASTER_PLAN.md
```

---

## 7. Implementation and Verification Roadmap

1. **Phase 1: Ecosystem Audit, Docs & Public GitHub Repo**
   - Document `0%` overlap, create public GitHub repo (`About` + 12-14 topics), add `LICENSE`, `.env.example`, `docs/`, and initial `README.md`.
2. **Phase 2: Supabase Schema & SQLite WAL Parity**
   - Author `docs/supabase_schema.sql` (`postmortemgraph_*` tables, RLS, rate-limit RPC) + SQLite parity.
3. **Phase 3: Python Postmortem Engine (`postmortemgraph/`, `api/`, `tests/`)**
   - Implement timeline/MTTR parser, evidence-linked `5-Whys` builder, blameless rewriter, action item validator, LangGraph `interrupt()` approval gate, Markdown/CSV exporters, and full `pytest` + `ruff` suite.
4. **Phase 4: Next.js Editorial Report UI (`src/`)**
   - Build `/`, `/actions`, `/report/[id]` with timeline ribbon, interactive `5-Whys` tree, blameless rewrite controls, lead approval gate, and A4 print stylesheet.
5. **Phase 5: Automated QA, Vercel Live Deployment & Responsive/A11y Audit**
   - Verify `pytest`, `ruff`, `tsc --noEmit`, `eslint .`, `next build`, deploy to Vercel, test live transcript -> report -> A4 flow, and run 6-viewport Playwright + accessibility checks.
6. **Phase 6 (Deferred to Final Stage): Branding, Screenshots & Demo GIF**
   - Logo, live screenshots, and `docs/images/postmortemgraph_demo.gif` deferred until the final stage.
