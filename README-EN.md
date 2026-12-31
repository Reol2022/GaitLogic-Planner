<div align="center">

# GaitLogic Planner

**Plan your next training week with the runs you actually completed.**

An open-source, self-hostable training planner and log for distance runners.

[**Live demo**](https://gait.reol2020.cn) · [Quick start](#quick-start) · [Screenshots](#system-introduction) · [Architecture](#architecture) · [Docs](docs/README.md) · [简体中文](README.md)

[![v0.18.0](https://img.shields.io/badge/version-v0.18.0-1855b0?style=flat-square)](docs/更新历史.md) [![AGPL-3.0-only](https://img.shields.io/badge/license-AGPL--3.0--only-087f75?style=flat-square)](LICENSE) ![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab?style=flat-square) ![Vue 3](https://img.shields.io/badge/Vue-3-278263?style=flat-square) · [Changelog](docs/更新历史.md)

</div>

## Why GaitLogic

Your plan lives in a spreadsheet, your runs are on your watch, and your notes are elsewhere. On Sunday, how do you decide whether next week’s plan still fits?

- **Compare planned and actual training.** See the scheduled workout, splits and perceived effort together. Extra runs stay distinct from completed assignments.
- **Check the evidence.** Gilo uses your training records. With retrieval enabled, you can inspect sources and their limitations.
- **Keep control of your schedule.** Review individual changes, request revisions, reject a proposal or approve it.
- **Control data access.** Host your own instance and choose which devices, model providers and external assistants to connect.

## Features

| Module | What you can do | Local availability |
| --- | --- | --- |
| Planning | Schedule cycles, blocks and workouts or import the [Excel template](templates/plan-import-template.xlsx) | Built in |
| Logging | Log today’s workout and perceived effort (RPE) | Built in, bulk backfill is opt-in |
| Progress and pacing | Compare calendar entries, rolling 7/28-day mileage and VDOT training paces | Built in, load and recovery are opt-in |
| AI plans | Generate, preview and apply a draft | Requires a model, conversational planning is opt-in |
| Gilo Coach | Ask about training data and inspect sources | Rule-based fallback by default, model and RAG configured separately |
| Weekly review | Review actual training and proposed changes | Statistics work independently, AI generation requires a model |
| Garmin and MCP | Sync activities and authorize external assistants | Device sync, remote MCP and plan writes are off by default |

## AI-assisted training

**Ask Gilo.** “How much less did I run this week? Which workouts didn’t go as planned?” Gilo compares workouts and logs and flags gaps that prevent a reliable conclusion.

**Build a plan.** Provide a race goal, recent mileage and available days. Preview the draft and calendar conflicts before applying it.

**Adjust next week.** A sample proposal might change Tuesday from 8 to 6 km and Thursday from 10 to 8 km, leaving other days unchanged. After approval the server rechecks permissions and data freshness. These distances are illustrative.

> AI plans and weekly proposals require your confirmation. Training guidance is informational and cannot replace medical or professional advice.

## Quick Start

- **Try the [live demo](https://gait.reol2020.cn).** Start in Today’s Workout, then compare plans and activities in Training Center. Use fictional data and avoid entering personal health information or device credentials.
- **Preview locally.** On Windows, follow the [isolated preview guide](docs/local-setup.md#preview) to try a temporary database with synthetic records.
- **Run your own instance.** Follow the local development steps below. For production, see the [deployment guide](docs/DEPLOYMENT.md).

### 1. Prepare the environment

Install Python 3.11+, Node.js 22 LTS with npm, and MySQL 8. Run commands from the repository root. Skip the first two lines if you already have the source.

```bash
git clone https://github.com/Reol2022/GaitLogic-Planner.git
cd GaitLogic-Planner
python -m venv .venv
```

Activate the virtual environment with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in Bash or zsh.

```bash
python -m pip install -e .
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

On first setup, copy [`.env.example`](.env.example) to `.env` without overwriting existing settings. Set `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD` and `MYSQL_DATABASE`. Use the generated random value for `JWT_SECRET_KEY`. Core training features need no model key.

### 2. Start the backend

Start MySQL and choose a dedicated development database. Initialization requires permission to create the database and tables and run schema upgrades.

```bash
python scripts/init_db.py
python -m uvicorn server.main:app --reload
```

Check [API health](http://127.0.0.1:8000/api/health). Expect `{"status":"ok"}`.

### 3. Start the web app

Use a second terminal. The dev proxy forwards `/api` to `http://127.0.0.1:8000` by default. Check for an existing `VITE_DEV_API_PROXY_TARGET` override before starting.

```bash
npm --prefix apps/web ci
npm --prefix apps/web run dev -- --host 127.0.0.1
```

Open the [local workspace](http://127.0.0.1:5174) and sign up. Create a cycle and a workout for today in Training Tools, log feedback in Today’s Workout and check the result in Training Center.

## Documentation

- [Documentation hub](docs/README.md) · [Setup and feature flags](docs/local-setup.md) · [Deployment](docs/DEPLOYMENT.md)
- [Gilo Coach](docs/agent/coach-agent-demo-v1.md) · [RAG maintenance](docs/rag/rag-2.0-architecture-and-maintenance.md) · [Weekly review](docs/weekly-review/langgraph-weekly-review-v1.md)
- [Garmin sync](docs/deployment/garmin-smart-sync.md) · [MCP tools and scopes](docs/mcp/TOOL_REGISTRY.md) · [Database schema](sql/schema.sql)

Some MCP queries can enqueue authorized sync jobs. External writes require separate feature flags, user authorization and scopes.

## System Introduction

These Chinese-language screenshots use fictional records and include unreleased features. The live demo may run a different version or configuration.

### Today’s workout

Check the session, target pace and recent mileage, then record perceived effort after your run.

![Today's workout and recent mileage](docs/assets/readme/desktop-today.png)

### Training calendar

Select a day to compare planned and actual distance, pace and activities.

![Training calendar with activity details](docs/assets/readme/desktop-training-calendar.png)

### Gilo Coach

Compare workouts in a conversation and expand citations to check their source and applicability.

![Gilo conversation and references](docs/assets/readme/desktop-gilo-coach.png)

### Mobile web

<p align="center"><img src="docs/assets/readme/mobile-today.png" alt="Today's workout and quick feedback in a mobile browser" width="320" /></p>

### Architecture

![Web, FastAPI, training services, AI, RAG, MCP and storage](docs/architecture/01-system-layered.png)

<details>
<summary>Gilo evidence retrieval and reasoning</summary>

![Read-only tools, evidence checks and output validation](docs/architecture/02-gilo.svg)

</details>

<details>
<summary>Weekly review and adaptive planning</summary>

![Weekly facts, proposals, approval and rollback with illustrative mileage](docs/architecture/03-weekly.svg)

</details>

[Download all three diagrams (PDF, Chinese)](docs/architecture/GaitLogic-Layered.pdf)

| Area | Components |
| --- | --- |
| Web and mobile | Vue 3 · TypeScript · Vite · Element Plus · ECharts · uni-app |
| API and storage | FastAPI · Pydantic 2 · SQLAlchemy 2 · MySQL 8 · openpyxl |
| AI and retrieval | OpenAI-compatible APIs · LangGraph · BM25 · RRF · optional Qdrant |
| Integration and testing | MCP · OAuth · OpenTelemetry · pytest · Vitest |

<details>
<summary>Repository layout</summary>

```text
apps/web/         Vue 3 desktop and mobile web workspace
web/ · mobile/    Cross-platform uni-app projects
packages/shared/  Shared contracts and styles
server/           API, training services, agents and MCP
planner_core/     Settings and data models
knowledge/        Public knowledge manifests and cards
sql/ · scripts/   Database schema and maintenance
tests/ · docs/    Tests and documentation
```

</details>

## Contributing

Share a training use case, improve device support, add tests or evaluate Gilo. Read the [contribution guide](CONTRIBUTING.md) first. Remove real training records, account details, keys and tokens from reports. Report vulnerabilities privately under the [security policy](SECURITY.md).

## Scope and license

GaitLogic focuses on personal running training. Social feeds, commerce and medical diagnosis are outside its scope.

[AGPL-3.0-only](LICENSE) · [Governance](OPEN_SOURCE_POLICY.md) · [Trademark policy](TRADEMARK.md)
