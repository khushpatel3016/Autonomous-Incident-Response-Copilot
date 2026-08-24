import logging
import time
from datetime import datetime
from sqlmodel import Session
from app.db import engine, Event, EventStatus, ShadowLedger, AgentRun
from app.agent.graph import build_workflow, get_checkpointer

logger = logging.getLogger(__name__)

def process_event_background(event_id: int):
    with Session(engine) as session:
        event = session.get(Event, event_id)
        if not event or event.status != EventStatus.PENDING:
            return

        event.status = EventStatus.PROCESSING
        session.add(event)
        session.commit()

        payload = event.payload
        run_id = payload.get("workflow_run", {}).get("id")
        repo = payload.get("repository", {}).get("name")
        owner = payload.get("repository", {}).get("owner", {}).get("login")

        if not all([run_id, repo, owner]):
            event.status = EventStatus.FAILED
            session.add(event)
            session.commit()
            return

        thread_id = f"evt_{event.id}"
        agent_run = AgentRun(
            event_id=event.id,
            thread_id=thread_id,
            status="running",
            token_usage={}
        )
        session.add(agent_run)
        session.commit()
        session.refresh(agent_run)

        initial_state = {
            "event_id": event.id,
            "thread_id": thread_id,
            "repo_owner": owner,
            "repo_name": repo,
            "run_id": run_id,
            "raw_logs": None,
            "failure_category": None,
            "diagnosis": None,
            "confidence_score": None,
            "proposed_fix": None,
            "risk_level": None,
            "token_usage": {}
        }

        start_time = time.time()
        try:
            checkpointer = get_checkpointer()
            graph = build_workflow().compile(checkpointer=checkpointer, interrupt_before=["execute_fix"])
            config = {"configurable": {"thread_id": initial_state["thread_id"]}}
            final_state = graph.invoke(initial_state, config=config)
            
            state_snapshot = graph.get_state(config)
            is_paused = bool(state_snapshot.next)
            logger.info(f"state_snapshot.next is {state_snapshot.next}")

            elapsed_ms = round((time.time() - start_time) * 1000, 2)
            event.status = EventStatus.DIAGNOSED
            session.add(event)

            if is_paused:
                agent_run.status = "paused"
            else:
                agent_run.status = "completed"
                agent_run.completed_at = datetime.utcnow()
                
            agent_run.latency_ms = elapsed_ms
            agent_run.execution_trace = {
                "failure_category": final_state.get("failure_category"),
                "confidence_score": final_state.get("confidence_score")
            }
            session.add(agent_run)

            # Only create ledger entry on the first run, when it pauses before execute_fix
            if is_paused:
                ledger = ShadowLedger(
                    event_id=event.id,
                    run_id=str(run_id),
                    failure_type=final_state.get("failure_category", "unknown"),
                    diagnosis=final_state.get("diagnosis", "Failed to generate diagnosis"),
                    proposed_fix=final_state.get("proposed_fix"),
                    risk_level=final_state.get("risk_level"),
                    status="pending_approval"
                )
                session.add(ledger)
            session.commit()

        except Exception as e:
            elapsed_ms = round((time.time() - start_time) * 1000, 2)
            logger.error(f"Execution failed for event {event_id}: {e}")
            session.rollback()
            event.status = EventStatus.FAILED
            session.add(event)
            if agent_run.id:
                agent_run.status = "failed"
                agent_run.latency_ms = elapsed_ms
                agent_run.completed_at = datetime.utcnow()
                agent_run.execution_trace = {"error": str(e)}
                session.add(agent_run)
            session.commit()

def resume_event_background(event_id: int):
    from sqlmodel import select
    with Session(engine) as session:
        event = session.get(Event, event_id)
        if not event:
            return

        thread_id = f"evt_{event.id}"
        agent_runs = session.exec(select(AgentRun).where(AgentRun.event_id == event.id).order_by(AgentRun.id.desc())).all()
        if not agent_runs:
            return
        agent_run = agent_runs[0]
        
        start_time = time.time()
        try:
            checkpointer = get_checkpointer()
            graph = build_workflow().compile(checkpointer=checkpointer, interrupt_before=["execute_fix"])
            config = {"configurable": {"thread_id": thread_id}}
            
            # Resume the graph
            final_state = graph.invoke(None, config=config)

            elapsed_ms = round((time.time() - start_time) * 1000, 2)

            agent_run.status = "completed"
            agent_run.completed_at = datetime.utcnow()
            agent_run.latency_ms = (agent_run.latency_ms or 0) + elapsed_ms
            
            # Update the shadow ledger based on execution
            ledger_entries = session.exec(select(ShadowLedger).where(ShadowLedger.event_id == event.id).order_by(ShadowLedger.id.desc())).all()
            if ledger_entries:
                ledger = ledger_entries[0]
                if final_state.get("approval_status") == "approved":
                    ledger.status = "remediated"
                else:
                    ledger.status = "rejected"
                session.add(ledger)
                
            session.add(agent_run)
            session.commit()

        except Exception as e:
            logger.error(f"Execution failed while resuming event {event_id}: {e}")
            session.rollback()
            agent_run.status = "failed"
            agent_run.completed_at = datetime.utcnow()
            session.add(agent_run)
            session.commit()