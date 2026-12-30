<div align="center">

# GaitLogic Planner

A training plan, workout log, progress review, and explainable AI coaching workspace for serious runners.

<p>
  <a href="docs/更新历史.md"><img alt="Version v0.18.0" src="https://img.shields.io/badge/version-v0.18.0-1976d2?style=flat-square" /></a>
  <a href="LICENSE"><img alt="License AGPL-3.0" src="https://img.shields.io/badge/license-AGPL--3.0-0d9488?style=flat-square" /></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white" />
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.115+-009688?style=flat-square&logo=fastapi&logoColor=white" />
  <img alt="Vue 3" src="https://img.shields.io/badge/Vue-3-42B883?style=flat-square&logo=vue.js&logoColor=white" />
  <img alt="MySQL 8.0+" src="https://img.shields.io/badge/MySQL-8.0+-4479A1?style=flat-square&logo=mysql&logoColor=white" />
</p>

<p>
  <a href="README.md">简体中文</a> ·
  <a href="#core-features">Features</a> ·
  <a href="#quick-start">Quick Start</a> ·
  <a href="#documentation">Documentation</a> ·
  <a href="#system-introduction">System Introduction</a> ·
  <a href="#boundaries-and-license">Scope &amp; License</a> ·
  <a href="docs/更新历史.md">Changelog</a>
</p>

</div>

---

## Core Features

GaitLogic Planner solves the fragmented-data problem common to serious runners: plans in spreadsheets, activities in watch apps, and reflections scattered across notes and chat threads. Built with multi-user data isolation, it organizes every workflow around one training loop:

```text
Plan  →  Execute & Log  →  Track Progress  →  Weekly Review
  ↑                                                │
  └──────── Adjust next week after approval ───────┘
```

| Stage | Problem solved | Key capabilities | Entry points (`apps/web/`) |
| --- | --- | --- | --- |
| **1. Plan** | Scattered schedules and pace zones | Cycle lifecycle, blocks & daily workouts, VDOT pace rules, Excel / AI draft import | `Tools Hub` · `AI Plan Builder` · `Data Management` · `Pace Calculator` |
| **2. Execute & Log** | Friction before and after daily runs | Today's session, quick Session RPE, full workout logs, backfill import, optional device sync | `Today` · `Workout Log` · `Device Sync` |
| **3. Track Progress** | Hard to align volume, runs, and load | Rolling 7/28-day mileage, monthly/weekly calendar, individual activities, runner state, load & recovery | `Training Center` (Progress / Calendar / Activities) · `Runner State` · `Load & Recovery` |
| **4. Weekly Review** | Reviews lack concrete, grounded follow-up | Deterministic weekly facts, reviewable proposals, explainable Gilo Q&A with citations, optional MCP | `Adaptive Weekly Review` · `Gilo Coach` |

### 1. Plan

- **Training cycles & blocks**: Cycles follow the `draft`, `active`, `completed`, and `archived` lifecycle with at most one `active` cycle per user. Activating a new cycle closes the previous one and marks future unfinished sessions as `superseded` while preserving completed logs, device links, and reviews.
- **VDOT / Daniels pace system**: Estimates an approximate VDOT from recent race results and maintains `REC / E / M / T1 / T2 / I / R` pace profiles and user pace rules. Age/sex grading is displayed strictly as a separate reference and never overrides training paces.
- **Standard template & structured plan import**: Download a standard Excel template to import cycles, blocks, and daily plans in bulk through a **draft preview → conflict/diff review → confirm apply** flow that protects completed workouts.
- **AI Plan Builder (draft-only)**: Generates structured plan drafts from mileage, recent PBs, target race, weekly availability, and injury/limitation notes, with async jobs, daily quota, cooldown, caching, and multi-format export (Excel, CSV, Markdown, JSON, ICS, and watch-reference CSV). **Drafts are never applied automatically; users must explicitly confirm.**

### 2. Execute & Log

- **Today's Workout default landing**: Opens directly onto today's session, target pace, recovery summary, and recent mileage so runners are not buried in heavy dashboards.
- **Quick feedback & full workout logs**: Log Session RPE (1–10) in one tap, or fill full logs with actual distance, duration, average pace, heart rate, main-set notes, sleep, HRV, morning HR, leg feel/pain, and a review note.
- **Completed workout backfill import**: Separate from future plan import; supports JSON, Excel, CSV, and structured TXT/Markdown with plan matching and field-level diffs before applying—never silently overwriting manual subjective notes.
- **Optional device sync (Data Sync / Garmin)**: Combines manual triggers with a background worker queue supporting polling, retries, deduplication, and same-day multi-activity handling. Disabled by default; when enabled, synced activities can be merged into `WorkoutLog` automatically or held for review.

### 3. Track Progress

- **Three-tab Training Center (Progress / Calendar / Activities)**: Unifies rolling 7/28-day mileage charts (bar/line toggle with honest gaps on missing days), training-type distribution, monthly/selected-week calendar views, and an individual activity list with detail drawer.
- **Honest metric definitions**: Clearly separates current calendar-week mileage from rolling 7-day mileage, reports training days, independent activities, planned completions, and mileage completion rate distinctly, and keeps unplanned runs, official plans, and confirmed rest days separate.
- **Runner State & Load/Recovery**: Combines rolling 7-day load, 28-day personal baseline, recovery check-ins, and data-quality flags via deterministic rules with manual snapshots and trend history. Incomplete data is explicitly marked as reference-only—no fabricated injury probabilities or single fatigue scores.

### 4. Weekly Review & Explainable Coaching

- **Adaptive weekly review**: Server-side Weekly Facts and deterministic rules run before generating a reviewable next-week Proposal Diff. Only explicit human approval plus server re-validation writes a new plan version, preserving audit history and rollback capability.
- **Gilo Coach (single continuous conversation)**: Grounds responses in read-only tools and deterministic rules rather than free-form model guessing:

```text
Training Facts (read-only tools) → Deterministic Rules (decision boundary) → Knowledge RAG (server-verified refs) → Bounded Explanation → Validator / Fallback
```

- **Trusted knowledge references & runner memory**: Citations are validated and materialized server-side (title, source, version, evidence level, and limitations), paired with interactive term annotations and structured metric cards. Cross-session memory is opt-in, and the chat model cannot write directly to official plans.
- **Optional MCP integration**: Ships six default read-only MCP tools for current plans, recent training, runner state, knowledge retrieval, activity details, and separately authorized recovery trends. Local plan-write proposals are opt-in and disabled by default; no workouts are pushed to devices.

> [!IMPORTANT]
> **AI & Training Safety Boundary**: All AI-generated plan drafts and weekly adjustment proposals remain drafts until explicitly confirmed by the user. Outputs are for training management only and **do not constitute medical diagnosis, rehabilitation advice, or professional coaching prescriptions**. For persistent pain or unusual fatigue, reduce load and consult a qualified professional.

**Version & Release Status**: The latest released version is **`v0.18.0`** (see the [changelog](docs/更新历史.md)). The redesigned `apps/web/` workbench and screenshots below reflect the current local main workspace (`Unreleased`) and are not yet deployed to production.

## Quick Start

Prerequisites: **Python 3.11+**, **Node.js 18+ (20+ recommended)**, and **MySQL 8.0+** (both runtime and DB integration tests use MySQL only—never SQLite).

### 1. Configure Environment Variables

```bash
cp .env.example .env
```

Edit `.env` with your MySQL credentials and a strong random `JWT_SECRET_KEY`. Optionally configure an OpenAI-compatible AI provider for plan draft generation:

```env
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your_password
MYSQL_DATABASE=gaitlogic_planner

JWT_SECRET_KEY=please-change-this-to-a-long-random-secret
ACCESS_TOKEN_EXPIRE_DAYS=7

# Optional: AI plan builder (OpenAI-compatible)
AI_API_KEY=your_api_key
AI_BASE_URL=https://api.deepseek.com
AI_MODEL=deepseek-v4-flash
AI_TIMEOUT_SECONDS=120
```

### 2. Start the Backend API

```bash
python -m pip install -e .
python scripts/init_db.py
uvicorn server.main:app --reload
```

The API runs at `http://127.0.0.1:8000` with interactive OpenAPI docs at `http://127.0.0.1:8000/docs`.

### 3. Start the New Web App (`apps/web/`)

`apps/web/` is the redesigned standard Web workbench (default dev port `5174`, with `VITE_API_BASE_URL=/api` in `apps/web/.env.development`). Explicitly point the Vite dev proxy to your local backend:

```powershell
# PowerShell
cd apps/web
npm install
$env:VITE_DEV_API_PROXY_TARGET = "http://127.0.0.1:8000"
npm run dev
```

```bash
# Bash / zsh
cd apps/web
npm install
VITE_DEV_API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev
```

Open `http://127.0.0.1:5174`. To preview locally against an isolated temporary MySQL 8 instance seeded with synthetic data, see [apps/web/scripts/start-local-preview.ps1](apps/web/scripts/start-local-preview.ps1) (requires a local MySQL 8 binary and never touches your existing database or `.env`).

> [!NOTE]
> When `VITE_DEV_API_PROXY_TARGET` is unset, `apps/web/vite.config.ts` falls back to a remote default target. Always set it explicitly to `http://127.0.0.1:8000` during local development.

### 4. Default Feature Flags (per `.env.example`)

| Variable | Default | Notes |
| --- | --- | --- |
| `SIMPLIFIED_WORKFLOW_ROLLOUT_MODE` | `all` | Simplified daily training workflow enabled by default |
| `COACH_AGENT_ENABLED` | `false` | External LLM for Gilo Coach disabled (deterministic read-only fallback active) |
| `COACH_AGENT_KNOWLEDGE_RETRIEVAL_ENABLED` | `false` | Training Knowledge RAG disabled until an index is built offline |
| `TRAINING_READINESS_ROLLOUT_MODE` | `off` | Load & recovery rollout (`off` / `allowlist` / `all`) |
| `WORKOUT_IMPORT_ROLLOUT_MODE` | `off` | Workout log backfill import rollout disabled by default |
| `GARMIN_SYNC_ROLLOUT_MODE` / `GARMIN_SMART_SYNC_ENABLED` | `off` / `false` | Garmin sync and Smart Sync disabled by default |
| `MCP_HTTP_ENABLED` / `MCP_OAUTH_ENABLED` / `MCP_TRAINING_PLAN_WRITE_ENABLED` | `false` | Remote MCP HTTP, OAuth, and plan writes disabled by default |
| `GILO_POST_RUN_ENABLED` / `GILO_PLAN_ACTIONS_ENABLED` | `false` | In-app post-run summaries and Web plan actions disabled by default |
| `SECURITY_CONTROLS_ENABLED` | `false` | Hardened rate-limit & admission controls disabled (migrate before enabling) |

### 5. First-Run Walkthrough & Local Verification

After opening `http://127.0.0.1:5174`:

1. Register and sign in (each user gets an isolated data space) and optionally walk through onboarding;
2. Open `Tools Hub` to draft a plan with `AI Plan Builder`, import a standard Excel template in `Data Management`, or create a cycle manually;
3. Check `Today` daily to record Session RPE, full workout logs, and recovery check-ins;
4. Track trends in `Training Center` (Progress / Calendar / Activities), ask `Gilo Coach`, and review proposals in `Adaptive Weekly Review`.

Local verification commands:

```bash
# Backend (MySQL integration tests skip automatically if no isolated MySQL is configured)
python -m pytest -q

# New Web app
cd apps/web
npm run typecheck
npm test
npm run build
```

## Documentation

| Category | Documents |
| --- | --- |
| **Index & History** | [Docs Center](docs/README.md) · [Changelog (ZH)](docs/更新历史.md) · [Workspace & Delivery Policy](docs/development/worktree-policy.md) |
| **Deployment & DB** | [Deployment Guide](docs/DEPLOYMENT.md) · [Redeploy Script](docs/REDEPLOY.md) · [Database Design (ZH)](md/数据库设计.md) · [Excel Field Mapping (ZH)](md/Excel字段映射.md) · [Backend Learning Guide](md/BACKEND_LEARNING_GUIDE.md) |
| **State & Weekly Review** | [Runner State Model](docs/training-knowledge/runner-state-model-v1.md) · [Runner State Inference](docs/training-knowledge/runner-state-inference-v1.md) · [Weekly Facts Domain](docs/weekly-review/weekly-facts-domain-v1.md) · [Weekly Data Quality](docs/weekly-review/weekly-facts-data-quality-v1.md) · [LangGraph Weekly Review](docs/weekly-review/langgraph-weekly-review-v1.md) |
| **Gilo, RAG & Evaluation** | [Coach Agent Architecture](docs/agent/coach-agent-architecture-v1.md) · [Coach Demo Guide](docs/agent/coach-agent-demo-v1.md) · [Knowledge Reference UI](docs/rag/training-knowledge-reference-ui-v1.md) · [Coach Eval v1 Results](docs/agent/evaluation/results/coach-agent-eval-v1.md) · [Learning Docs Index](docs/learning/README.md) |
| **Sync & MCP** | [Garmin Smart Sync](docs/deployment/garmin-smart-sync.md) · [MCP Local Plan Write](docs/MCP_TRAINING_PLAN_WRITE.md) · [MCP Tool Registry](docs/mcp/TOOL_REGISTRY.md) |
| **Open Source Governance** | [LICENSE](LICENSE) · [Open Source Policy](OPEN_SOURCE_POLICY.md) · [Contributing](CONTRIBUTING.md) · [Security Policy](SECURITY.md) · [Trademark Notice](TRADEMARK.md) |

## System Introduction

All screenshots below were captured with the Antigravity browser directly from `apps/web/` backed by a local isolated demo server and 100% fictional runner data (`Unreleased` local workspace). The UI is currently Chinese-first.

### Today's Workout (Desktop)

![GaitLogic Planner desktop Today's Workout workbench showing four KPI cards, today's 10 km marathon-pace workout, recovery summary, and rolling 7-day mileage chart](docs/assets/readme/desktop-today.png)

- **Four complementary KPIs**: Separates current calendar-week mileage (`17.2 km`), rolling 7-day independent activities (`5`), training days / completed planned sessions (`5`), and 7-day load change (`+8.9%`).
- **Today's primary workout card**: Surfaces the scheduled session (`10 km` steady marathon-pace run), target pace, workout-type tag, completion actions, and a 1–10 Session RPE selector.
- **Gilo & recovery summary**: Right-hand cards focus on today's actionable note plus three core status indicators (fatigue signal, runner trend, recovery check-in), moving detailed rules and data-quality metadata into drill-down views.
- **Rolling mileage & upcoming sessions**: Reuses the Training Center's 7/28-day rolling mileage chart alongside upcoming workouts.

### Training Center · Calendar (Desktop)

![GaitLogic Planner desktop Training Center calendar view showing monthly totals, the December training grid, and the detail panel for 2026-12-29](docs/assets/readme/desktop-training-calendar.png)

- **Unified three-tab layout**: A segmented control switches between **Progress / Calendar / Activities**, with quick links to daily workouts and extended statistics.
- **Clear monthly counts**: Reports actual vs. planned mileage (`198.3 / 212.0 km`), training days vs. independent activities (`24 / 24`), planned completions (`24/26`), and mileage completion rate (`94%`).
- **Explicit calendar markers**: Visually distinguishes logged activities, official planned sessions, confirmed rest days, and today's highlight, with month/week toggle and cycle filtering.
- **Right-hand day detail panel**: Clicking any date (e.g., `2026-12-29`) displays planned content, actual distance, average pace, heart rate, RPE, and logged activities with a direct edit button.

### Gilo Coach & Knowledge References (Desktop)

![GaitLogic Planner desktop Gilo Coach view showing a Q&A turn grounded in demo training records, a summary table, the live training context rail, and an expanded knowledge citation card](docs/assets/readme/desktop-gilo-coach.png)

- **Single continuous conversation + context rail**: Pairs a focused chat column with a live right-hand rail showing today's plan, readiness status, and an explicit non-auto-write notice.
- **Fact-first structured answers**: Summarizes recent logged workouts in a clean table, highlights inline training terms (`M pace`, `RPE`), and provides conservative pacing guidance with a non-medical disclaimer.
- **Verifiable knowledge citations**: Deduplicated references start collapsed under *Training Knowledge References* and expand to show title, source summary, version, evidence level, and limitations—all validated and materialized by the server.
- **Read-only boundary**: The chat model cannot edit official schedules directly; plan changes require a separate approval flow.

### Mobile Web (Today's Workout)

<p align="center">
  <img src="docs/assets/readme/mobile-today.png" alt="GaitLogic Planner mobile web Today's Workout page showing the workout card, Session RPE selector, Gilo summary, and floating bottom navigation bar" width="320" />
</p>

- **Mobile-first card priority**: At `390×844`, the workbench collapses into equal-width stacked cards prioritizing date/cycle, today's workout, touch-friendly `2×5` Session RPE controls, and Gilo's daily prompt.
- **Floating bottom dock**: Replaces the desktop sidebar with a floating glass bottom bar (`Today / Training / Gilo / Tools / Me`) designed for one-handed navigation.
- **Shared codebase & design tokens**: Header integrates device sync status, notifications, dark/light toggle, and appearance settings using the same `apps/web/` codebase as desktop.

### Navigation & Key Entry Points

- **Five primary tabs**: `Today` (`/today`), `Training Center` (`/training-calendar`), `Gilo Coach` (`/coach`), `Tools Hub` (`/tools`), and `Me & Settings` (`/my`).
- **Tools Hub entries**: Core `2×2` grid (`AI Plan Builder`, `Load & Recovery`, `Pace Calculator`, `Data Management`) plus `Runner State`, `Pace Rules`, `Device Sync`, `Adaptive Weekly Review`, and `Training Cycles`.
- **Desktop productivity**: Includes a `Ctrl+K` quick command palette, collapsible sidebar, header device sync indicator, and global notification center.

### Architecture & Repository Layout

```text
apps/web (Vue 3)  /  mobile (uni-app)
              │  REST / SSE (/api/*)
              ▼
      server/ (FastAPI API Layer)
   ┌──────────┼───────────┬────────────┐
   ▼          ▼           ▼            ▼
Training &   Rules &     Coach Agent   MCP Server
Sync Queue   Review      & RAG Guard   (read-only default)
   └──────────┴───────────┴────────────┘
              │
              ▼
   MySQL 8.0+  ·  Versioned Knowledge Index (var/)
```

```text
Gaitlogic-planner/
├── apps/web/          # Redesigned standard Web workbench (Vue 3 + TypeScript + Vite)
├── packages/shared/   # Shared design tokens, motion, and cross-client contracts
├── server/            # FastAPI routes, services, Coach Agent, RAG, and MCP
├── planner_core/      # SQLAlchemy ORM models, config, and enums
├── knowledge/         # Training knowledge manifests, summaries, and source metadata
├── sql/               # MySQL schema definitions (no Alembic)
├── scripts/           # DB init, knowledge indexing, and evaluation scripts
├── tests/             # pytest unit and MySQL integration tests
└── docs/              # Design docs, acceptance reports, changelog, and screenshots
```

| Layer | Technologies |
| --- | --- |
| Frontend | Vue 3, TypeScript, Vite, Element Plus, ECharts, Axios |
| Backend | FastAPI, SQLAlchemy 2.x, MySQL 8.0+, PyMySQL, Pydantic 2.x, pydantic-settings |
| AI / RAG / Workflow | OpenAI-compatible SDK, LangGraph, BM25 / Dense Exact / Hybrid RRF (optional Qdrant / Reranker) |
| Import & Tooling | openpyxl, MCP, pytest |
| Deployment | Gunicorn, Uvicorn Worker, Nginx |

## Boundaries and License

| In Scope | Out of Scope |
| --- | --- |
| Training cycles, blocks, daily plans, and workout logs | Social feeds, timelines, or direct messaging |
| VDOT pace calculation, pace rules, and analytics | Ads, paid subscriptions, or storefronts |
| Standard Excel plan import and completed log backfill | Full GPS track or per-second location storage |
| Load/recovery trends, Runner State, and opt-in device sync | Medical diagnosis, injury probabilities, or rehab prescriptions |
| AI plan drafts, weekly review proposals, and explainable Gilo | Allowing AI to overwrite official plans without user confirmation |

- **Versions**: Product / backend / `apps/web/` version is **`0.18.0`** (`pyproject.toml`, `server/main.py`, `apps/web/package.json`, `server/mcp/catalog.py`). Unified mobile packages (`web/`, `mobile/`) are currently **`0.1.0`**.
- **License**: Licensed under **`AGPL-3.0-only`**. See [LICENSE](LICENSE) for full terms. Modified versions offered over a network must make their corresponding source code available to users in accordance with the license.
- **Governance**: [Open Source Policy](OPEN_SOURCE_POLICY.md) · [Contributing](CONTRIBUTING.md) · [Security Policy](SECURITY.md) · [Trademark Notice](TRADEMARK.md)

When opening issues or pull requests, never include real user data, API keys, tokens, database dumps, or unredacted logs. Report vulnerabilities privately per [SECURITY.md](SECURITY.md).
