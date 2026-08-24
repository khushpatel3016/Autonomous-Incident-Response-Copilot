from typing import Any, cast

from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from app.config import settings
from app.agent.state import IncidentState
from app.agent.nodes import (
    fetch_logs_node,
    classify_and_diagnose_node,
    generate_fix_node,
    score_risk_node,
    execute_fix_node
)

# Persistent in-memory checkpointer for local dev/testing
_memory_checkpointer = MemorySaver()

def route_after_diagnosis(state: IncidentState) -> str:
    confidence = state.get("confidence_score") or 0.0
    if confidence < 0.75:
        return "flag_for_human_review"
    return "generate_fix"

def flag_human_review_node(state: IncidentState) -> IncidentState:
    return {**state, "diagnosis": f"[LOW CONFIDENCE] {state.get('diagnosis', 'Needs human assessment')}"}

def build_workflow():
    workflow = StateGraph(IncidentState)
    workflow.add_node("fetch_logs", fetch_logs_node)
    workflow.add_node("diagnose", classify_and_diagnose_node)
    workflow.add_node("flag_for_human_review", flag_human_review_node)
    workflow.add_node("generate_fix", generate_fix_node)
    workflow.add_node("score_risk", score_risk_node)
    workflow.add_node("execute_fix", execute_fix_node)
    
    workflow.add_edge(START, "fetch_logs")
    workflow.add_edge("fetch_logs", "diagnose")
    workflow.add_conditional_edges(
        "diagnose",
        route_after_diagnosis,
        {
            "flag_for_human_review": "flag_for_human_review",
            "generate_fix": "generate_fix"
        }
    )
    workflow.add_edge("flag_for_human_review", END)
    workflow.add_edge("generate_fix", "score_risk")
    workflow.add_edge("score_risk", "execute_fix")
    workflow.add_edge("execute_fix", END)
    
    return workflow

def get_checkpointer():
    if settings.DATABASE_URL.startswith("sqlite"):
        return _memory_checkpointer

    try:
        from psycopg import connect
        from psycopg.rows import dict_row
        from langgraph.checkpoint.postgres import PostgresSaver

        conn = cast(Any, connect(settings.DATABASE_URL, autocommit=True, row_factory=dict_row))
        checkpointer = PostgresSaver(conn)
        checkpointer.setup()
        return checkpointer
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(f"PostgresSaver setup failed ({e}), falling back to MemorySaver.")
        return _memory_checkpointer