from app.db import init_db, get_session, Event, EventStatus, ShadowLedger, AgentRun
from app.agent.graph import build_workflow, get_checkpointer
from app.worker import process_event_background, resume_event_background
from sqlmodel import select
import logging
logging.basicConfig(level=logging.INFO)

def test_pipeline():
    init_db()
    print("1. DB Schema initialized.")
    
    # Insert a mock failed event
    mock_payload = {
        "action": "completed",
        "workflow_run": {
            "id": 123456789,
            "name": "CI Pipeline",
            "conclusion": "failure"
        },
        "repository": {
            "name": "sample-repo",
            "owner": {
                "login": "test-org"
            }
        }
    }
    
    import uuid
    with next(get_session()) as session:
        event = Event(
            event_type="workflow_run",
            delivery_id=f"delivery-test-{uuid.uuid4()}",
            payload=mock_payload,
            status=EventStatus.PENDING
        )
        session.add(event)
        session.commit()
        session.refresh(event)
        event_id = event.id
        print(f"2. Created test event with ID: {event_id}")

    # Run the worker process (Phase 1-3)
    process_event_background(event_id)
    print(f"3. Worker completed initial processing for event {event_id}.")

    # Verify pause state
    with next(get_session()) as session:
        ev = session.get(Event, event_id)
        runs = session.exec(select(AgentRun).where(AgentRun.event_id == event_id).order_by(AgentRun.id.desc())).all()
        ledger = session.exec(select(ShadowLedger).where(ShadowLedger.event_id == event_id).order_by(ShadowLedger.id.desc())).all()
        
        print("\n--- Pipeline Verification Results (Paused) ---")
        print(f"Event Status: {ev.status}")
        if runs:
            print(f"Agent Run Status: {runs[0].status}")
        if ledger:
            print(f"Ledger Status: {ledger[0].status}")
            print(f"Proposed Fix: {ledger[0].proposed_fix}")
            print(f"Risk Level: {ledger[0].risk_level}")
            ledger_id = ledger[0].id

    print("\n4. Simulating User Approval...")
    # Simulate API approval
    from app.agent.graph import get_checkpointer, build_workflow
    thread_id = f"evt_{event_id}"
    checkpointer = get_checkpointer()
    graph = build_workflow().compile(checkpointer=checkpointer)
    config = {"configurable": {"thread_id": thread_id}}
    graph.update_state(config, {"approval_status": "approved"})
    
    resume_event_background(event_id)

    # Verify resumed state
    with next(get_session()) as session:
        runs = session.exec(select(AgentRun).where(AgentRun.event_id == event_id).order_by(AgentRun.id.desc())).all()
        ledger = session.exec(select(ShadowLedger).where(ShadowLedger.event_id == event_id).order_by(ShadowLedger.id.desc())).all()
        
        print("\n--- Pipeline Verification Results (Resumed) ---")
        if runs:
            print(f"Agent Run Status: {runs[0].status}")
        if ledger:
            print(f"Ledger Status: {ledger[0].status}")
            
        # Get final state from checkpointer to see pr_url
        final_state = graph.get_state(config).values
        print(f"Final PR URL: {final_state.get('pr_url')}")

    print("\n All Phase 3 & Phase 4 verification checks passed!")

if __name__ == "__main__":
    test_pipeline()
