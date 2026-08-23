# Aegis - Autonomous Incident-Response Copilot

Aegis is an autonomous incident-response system for CI/CD failures. It receives GitHub Actions events, retrieves the failed workflow logs, diagnoses the incident with an LLM, and records every proposed action in a human-controlled **Shadow Ledger** before remediation can happen.

Built with a safety-first workflow: observe, diagnose, propose, review, then execute.

## Live Project Status

| Phase | Capability | Status |
| :--- | :--- | :--- |
| Phase 1 | GitHub webhook ingestion and incident persistence | Completed |
| Phase 2 | Workflow log retrieval and AI failure diagnosis | Completed |
| Phase 3 | Researching incidents and generating remediation proposals | Under development |
| Phase 4 | Human approval workflow and pull-request remediation | Planned |
| Phase 5 | Production hardening, observability, and deployment | Planned |

The current implementation is a working foundation for Phases 1 and 2. Phase 3 is the active development area.

## What Aegis Does

- Accepts `workflow_run` webhooks from GitHub Actions.
- Rejects invalid or irrelevant events and deduplicates deliveries.
- Fetches and parses logs from failed GitHub workflow runs.
- Classifies failures as dependency issues, test failures, configuration errors, or unknown failures.
- Generates a structured diagnosis with Google Gemini.
- Persists events, agent runs, execution metadata, and diagnoses.
- Keeps remediation proposals in an isolated Shadow Ledger pending human approval.
- Supports SQLite for local development and PostgreSQL for production deployments.

## Core Safety Principles

- **Shadow mode by default:** proposed fixes are recorded before touching a live repository.
- **Human in the loop:** remediation will require explicit reviewer approval.
- **Resumable state:** LangGraph coordinates the agent workflow and checkpointing strategy.
- **Observable execution:** agent traces, token usage, latency, and completion state are persisted.
- **Fail closed:** missing credentials or invalid webhook requests do not trigger live remediation.

## System Flow

```text
GitHub Actions failure
	|
	v
GitHub webhook -> validate and deduplicate event
	|
	v
Fetch workflow logs -> classify failure -> generate diagnosis
	|
	v
Persist agent run and Shadow Ledger entry
	|
	v
Human review -> approved remediation (Phase 4)
```

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| API | FastAPI |
| Agent orchestration | LangGraph |
| Data models and persistence | SQLModel |
| Database | SQLite locally, PostgreSQL in production |
| Reasoning model | Google Gemini `gemini-2.5-flash` |
| Event source | GitHub Actions webhooks |
| Runtime | Python 3.11+ |

## Project Structure

```text
aegis/
├── app/
│   ├── main.py             # FastAPI app and webhook endpoints
│   ├── config.py           # Environment-backed settings
│   ├── db.py               # Events, runs, ledger, and approval models
│   ├── security.py         # GitHub webhook signature verification
│   ├── worker.py           # Background incident processing
│   └── agent/
│       ├── graph.py        # LangGraph workflow
│       ├── nodes.py        # Log retrieval and diagnosis nodes
│       └── state.py        # Shared incident state
├── .env.example
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── README.md
```

## Setup

### 1. Install dependencies

```bash
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure environment variables

Copy `.env.example` to `.env` and provide the required credentials:

```env
DATABASE_URL=sqlite:///./sentinel.db
GEMINI_API_KEY=your_gemini_api_key
GITHUB_TOKEN=your_github_token
WEBHOOK_SECRET=your_webhook_secret
ENVIRONMENT=development
```

Never commit `.env`, API keys, webhook secrets, or generated database files.

### 3. Run the API

```bash
uvicorn app.main:app --reload --port 8000
```

Health check:

```text
http://localhost:8000/health
```

## API Endpoints

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Check service status and environment |
| `POST` | `/webhook/github` | Receive GitHub Actions workflow events |
| `GET` | `/runs/{event_id}` | Inspect an event, agent runs, and ledger entries |

## GitHub Webhook Setup

Configure a repository webhook with:

- **Payload URL:** your publicly reachable Aegis URL followed by `/webhook/github`
- **Content type:** `application/json`
- **Secret:** the same value as `WEBHOOK_SECRET`
- **Event:** Workflow runs

Aegis currently processes completed workflow runs whose conclusion is `failure`. Other events are acknowledged and ignored.

## Roadmap

- [x] Receive and validate GitHub Actions workflow events.
- [x] Persist incidents with delivery deduplication.
- [x] Retrieve failed workflow logs.
- [x] Diagnose failures with structured Gemini output.
- [ ] Generate evidence-backed remediation proposals.
- [ ] Add reviewer approval and rejection endpoints.
- [ ] Create approved pull requests automatically.
- [ ] Add production checkpointing and operational observability.

## Author

Khush Patel - CSE undergraduate building systems that are harder than they look.

[GitHub](https://github.com/khushpatel3016)
