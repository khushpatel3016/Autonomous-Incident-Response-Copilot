from datetime import datetime
import enum
from typing import Any, ClassVar, Dict, Optional
from sqlmodel import SQLModel, Field, create_engine, Session, JSON, Column
from app.config import settings

class EventStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    DIAGNOSED = "diagnosed"
    FAILED = "failed"

class Event(SQLModel, table=True):
    __tablename__: ClassVar[str] = "events"
    id: Optional[int] = Field(default=None, primary_key=True)
    event_type: str = Field(index=True)
    delivery_id: str = Field(unique=True, index=True)
    payload: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    status: EventStatus = Field(default=EventStatus.PENDING, index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)

class ShadowLedger(SQLModel, table=True):
    __tablename__: ClassVar[str] = "shadow_ledger"
    id: Optional[int] = Field(default=None, primary_key=True)
    event_id: int = Field(foreign_key="events.id", index=True)
    run_id: str = Field(index=True)
    failure_type: str
    diagnosis: str
    proposed_fix: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    risk_level: Optional[str] = Field(default=None)
    status: str = Field(default="pending_approval", index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)

class AgentRun(SQLModel, table=True):
    __tablename__: ClassVar[str] = "agent_runs"
    id: Optional[int] = Field(default=None, primary_key=True)
    event_id: int = Field(foreign_key="events.id", index=True)
    thread_id: str = Field(index=True)
    status: str = Field(default="running", index=True) # running, completed, failed
    execution_trace: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    token_usage: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    latency_ms: Optional[float] = Field(default=None)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = Field(default=None)

class Approval(SQLModel, table=True):
    __tablename__: ClassVar[str] = "approvals"
    id: Optional[int] = Field(default=None, primary_key=True)
    ledger_id: int = Field(foreign_key="shadow_ledger.id", index=True)
    status: str = Field(default="pending", index=True) # pending, approved, rejected
    reviewer: Optional[str] = Field(default=None)
    feedback: Optional[str] = Field(default=None)
    pr_url: Optional[str] = Field(default=None)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    decided_at: Optional[datetime] = Field(default=None)

engine_kwargs: Dict[str, Any] = {"pool_pre_ping": True}
if settings.DATABASE_URL.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}

engine = create_engine(settings.DATABASE_URL, **engine_kwargs)

def init_db():
    SQLModel.metadata.create_all(engine)

def get_session():
    with Session(engine) as session:
        yield session