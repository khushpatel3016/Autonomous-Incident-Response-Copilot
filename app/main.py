import json
from fastapi import FastAPI, BackgroundTasks, Request, Depends, HTTPException, Header
from sqlmodel import Session, select
from app.db import init_db, get_session, Event, EventStatus, ShadowLedger, AgentRun, Approval
from app.worker import process_event_background, resume_event_background
from app.security import verify_github_signature
from app.config import settings
from pydantic import BaseModel

class ApprovalRequest(BaseModel):
    decision: str
    feedback: str = ""

app = FastAPI(title=settings.PROJECT_NAME)

@app.on_event("startup")
def on_startup():
    init_db()

@app.get("/health")
def health_check():
    return {"status": "ok", "project": settings.PROJECT_NAME, "env": settings.ENVIRONMENT}

@app.post("/webhook/github")
async def github_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_github_event: str = Header(None),
    x_github_delivery: str | None = Header(None),
    session: Session = Depends(get_session)
):
    if not x_github_delivery:
        raise HTTPException(status_code=400, detail="Missing X-GitHub-Delivery header")

    if x_github_event != "workflow_run":
        return {"status": "ignored", "reason": "Not a workflow_run event"}

    raw_body = await verify_github_signature(request, settings.WEBHOOK_SECRET)
    payload = json.loads(raw_body.decode("utf-8"))

    if payload.get("action") != "completed" or payload.get("workflow_run", {}).get("conclusion") != "failure":
        return {"status": "ignored", "reason": "Workflow did not fail"}

    existing = session.exec(select(Event).where(Event.delivery_id == x_github_delivery)).first()
    if existing:
        return {"status": "duplicate"}

    event = Event(event_type=x_github_event, delivery_id=x_github_delivery, payload=payload)
    session.add(event)
    session.commit()
    session.refresh(event)

    if event.id is None:
        raise HTTPException(status_code=500, detail="Failed to persist event")

    background_tasks.add_task(process_event_background, event.id)
    return {"status": "queued", "event_id": event.id}

@app.get("/runs/{event_id}")
def get_run_details(event_id: int, session: Session = Depends(get_session)):
    event = session.get(Event, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    ledger_entries = session.exec(
        select(ShadowLedger).where(ShadowLedger.event_id == event_id)
    ).all()
    agent_runs = session.exec(
        select(AgentRun).where(AgentRun.event_id == event_id)
    ).all()
    return {
        "event": event,
        "agent_runs": agent_runs,
        "shadow_ledger": ledger_entries
    }

@app.post("/approvals/{ledger_id}/decision")
def submit_approval(
    ledger_id: int, 
    req: ApprovalRequest, 
    background_tasks: BackgroundTasks, 
    session: Session = Depends(get_session)
):
    ledger = session.get(ShadowLedger, ledger_id)
    if not ledger:
        raise HTTPException(status_code=404, detail="Ledger entry not found")
        
    if ledger.status != "pending_approval":
        raise HTTPException(status_code=400, detail="Ledger is not pending approval")
        
    approval = Approval(
        ledger_id=ledger.id,
        decision=req.decision,
        reasoning=req.feedback
    )
    session.add(approval)
    
    from app.agent.graph import get_checkpointer, build_workflow
    thread_id = f"evt_{ledger.event_id}"
    checkpointer = get_checkpointer()
    graph = build_workflow().compile(checkpointer=checkpointer)
    config = {"configurable": {"thread_id": thread_id}}
    graph.update_state(config, {"approval_status": req.decision})
    
    session.commit()
    
    background_tasks.add_task(resume_event_background, ledger.event_id)
    
    return {"status": "accepted", "decision": req.decision}