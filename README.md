# Aegis / Sentinel — Autonomous Incident-Response Copilot

A multi-agent incident response system that watches CI/CD and infrastructure events, diagnoses failures using **LangGraph**-orchestrated agents, proposes fixes into an air-gapped **Shadow Ledger**, and executes only after human approval.

---

## 🏛️ Core Architectural Principles

- **Shadow-Mode by Default:** Every agent-proposed patch or fix is written to an air-gapped ledger (`shadow_ledger`) before anything touches a live repository.
- **Human-in-the-Loop (HITL) Gate:** Real fixes (PR creation / remediation) only execute after explicit human review and approval.
- **Stateful & Resumable:** LangGraph state machine with checkpointing (`PostgresSaver` in production, `MemorySaver` in local dev).
- **Fully Observable:** Every node transition, token metric, and latency is captured in `agent_runs`.

---

## ⚡ Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Agent Orchestration** | LangGraph (StateGraph + Checkpointing) |
| **Backend API** | FastAPI + SQLModel |
| **Database** | PostgreSQL / SQLite |
| **Reasoning LLM** | Google Gemini (gemini-2.5-flash) |
| **Event Source** | GitHub Actions Webhooks |

---

## 🚀 Getting Started

### 1. Installation
```bash
python -m venv .venv
source .venv/bin/activate  # Or on Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configuration
Copy `.env.example` to `.env` and fill in your keys:
```env
DATABASE_URL=sqlite:///./sentinel.db
GEMINI_API_KEY=your_gemini_api_key
GITHUB_TOKEN=your_github_token
WEBHOOK_SECRET=your_webhook_secret
```

### 3. Run the Backend
```bash
uvicorn app.main:app --reload --port 8000
```
