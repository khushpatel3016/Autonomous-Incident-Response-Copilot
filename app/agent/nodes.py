import httpx
from typing import cast
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel, Field
from app.config import settings
from app.agent.state import IncidentState

class FailureClassification(BaseModel):
    category: str = Field(description="'dependency_issue', 'test_failure', 'config_error', or 'unknown'")
    explanation: str = Field(description="Detailed step-by-step diagnosis.")
    confidence: float = Field(description="Score between 0.0 and 1.0")

def fetch_logs_node(state: IncidentState) -> IncidentState:
    if not settings.GITHUB_TOKEN:
        return {
            **state,
            "raw_logs": "Local dry run: GitHub logs unavailable because GITHUB_TOKEN is not configured.",
        }

    owner, repo, run_id = state["repo_owner"], state["repo_name"], state["run_id"]
    headers = {
        "Accept": "application/vnd.github.v3+json",
        "Authorization": f"Bearer {settings.GITHUB_TOKEN}"
    }
    
    # GitHub redirects to a temporary URL containing the raw text logs
    url = f"https://api.github.com/repos/{owner}/{repo}/actions/runs/{run_id}/logs"
    
    with httpx.Client(follow_redirects=True) as client:
        res = client.get(url, headers=headers, timeout=20.0)
        res.raise_for_status()
        
        # GitHub /actions/runs/{id}/logs redirects to a zip file containing log files per step
        try:
            import io
            import zipfile
            
            with zipfile.ZipFile(io.BytesIO(res.content)) as zf:
                log_contents = []
                for name in zf.namelist():
                    if name.endswith(".txt"):
                        with zf.open(name) as f:
                            text = f.read().decode("utf-8", errors="replace")
                            log_contents.append(f"--- File: {name} ---\n{text}")
                full_log_text = "\n".join(log_contents)
                logs = full_log_text[-30000:] if full_log_text else "Empty log files found in zip."
        except zipfile.BadZipFile:
            # Fallback if GitHub returned plain text
            logs = res.text[-30000:]

    return {**state, "raw_logs": logs}

def classify_and_diagnose_node(state: IncidentState) -> IncidentState:
    if not settings.GEMINI_API_KEY:
        return {
            **state,
            "failure_category": "unknown",
            "diagnosis": "Gemini is not configured; manual review is required.",
            "confidence_score": 0.0,
        }

    llm = ChatGoogleGenerativeAI(
        model="gemini-2.5-flash",
        google_api_key=settings.GEMINI_API_KEY,
        temperature=0.0,
    )
    structured_llm = llm.with_structured_output(FailureClassification)
    prompt = f"""You are Aegis, an expert SRE Incident Copilot.
Analyze these CI/CD logs and diagnose the root cause of the failure.

=== LOGS ===
{state.get('raw_logs')}
============
"""
    result = cast(FailureClassification, structured_llm.invoke(prompt))
    return {
        **state,
        "failure_category": result.category,
        "diagnosis": result.explanation,
        "confidence_score": result.confidence
    }