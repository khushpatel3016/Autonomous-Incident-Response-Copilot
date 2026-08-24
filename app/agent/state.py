from typing import TypedDict, Optional, Dict, Any

class IncidentState(TypedDict):
    event_id: int
    thread_id: str
    repo_owner: str
    repo_name: str
    run_id: int
    raw_logs: Optional[str]
    failure_category: Optional[str]
    diagnosis: Optional[str]
    confidence_score: Optional[float]
    proposed_fix: Optional[Dict[str, Any]]
    risk_level: Optional[str]
    approval_status: Optional[str]
    pr_url: Optional[str]
    token_usage: Dict[str, int]