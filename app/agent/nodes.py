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
            "confidence_score": 1.0,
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

class FixProposal(BaseModel):
    file_path: str = Field(description="Path to the file to modify")
    patch_content: str = Field(description="The proposed content or unified diff")
    explanation: str = Field(description="Explanation of the fix")

def generate_fix_node(state: IncidentState) -> IncidentState:
    if not settings.GEMINI_API_KEY:
        return {**state, "proposed_fix": {"error": "LLM not configured"}}

    llm = ChatGoogleGenerativeAI(
        model="gemini-2.5-flash",
        google_api_key=settings.GEMINI_API_KEY,
        temperature=0.2,
    )
    structured_llm = llm.with_structured_output(FixProposal)
    prompt = f"""You are Aegis, an expert SRE Incident Copilot.
Based on the following diagnosis of a CI/CD failure, propose a concrete fix.

=== DIAGNOSIS ===
{state.get('diagnosis')}
=================

Generate a structured fix proposal including the file path and the patch/content.
"""
    try:
        result = cast(FixProposal, structured_llm.invoke(prompt))
        proposed_fix = {
            "file_path": result.file_path,
            "patch_content": result.patch_content,
            "explanation": result.explanation
        }
    except Exception as e:
        proposed_fix = {"error": str(e)}

    return {**state, "proposed_fix": proposed_fix}

class RiskScore(BaseModel):
    risk_level: str = Field(description="'low', 'medium', or 'high'")
    reasoning: str = Field(description="Explanation for the assigned risk level")

def score_risk_node(state: IncidentState) -> IncidentState:
    if not settings.GEMINI_API_KEY:
        return {**state, "risk_level": "unknown"}

    llm = ChatGoogleGenerativeAI(
        model="gemini-2.5-flash",
        google_api_key=settings.GEMINI_API_KEY,
        temperature=0.0,
    )
    structured_llm = llm.with_structured_output(RiskScore)
    prompt = f"""You are Aegis, a strict Risk Assessment Engine.
Assess the risk of applying the following proposed fix to a production codebase.
Risk levels:
- 'low': simple version bumps, minor config tweaks, typo fixes.
- 'medium': logic changes, dependency upgrades (minor/major), infrastructure changes.
- 'high': database schema changes, destructive operations, broad permission grants.

=== PROPOSED FIX ===
{state.get('proposed_fix')}
====================
"""
    try:
        result = cast(RiskScore, structured_llm.invoke(prompt))
        risk = result.risk_level.lower()
    except Exception:
        risk = "unknown"

    return {**state, "risk_level": risk}

def execute_fix_node(state: IncidentState) -> IncidentState:
    # This node runs AFTER human approval.
    approval = state.get("approval_status")
    
    if approval != "approved":
        return {**state, "pr_url": "Fix was rejected or not approved."}

    # In a real system, this is where we'd use PyGithub or httpx to open a real PR
    # For now, we mock the PR creation
    owner = state.get("repo_owner")
    repo = state.get("repo_name")
    
    mock_pr_url = f"https://github.com/{owner}/{repo}/pull/mock_123"
    
    return {**state, "pr_url": mock_pr_url}