from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    session_id: str = Field(default="demo-session", min_length=1, max_length=80)
    confirm_create_ticket: bool = False


class Citation(BaseModel):
    chunk_id: str
    document_id: str
    title: str
    snippet: str
    score: float


class TraceStep(BaseModel):
    node: str
    operation: str
    detail: str
    duration_ms: float = 0


class ProposedAction(BaseModel):
    type: Literal["create_ticket"] = "create_ticket"
    reason: str


class ChatResponse(BaseModel):
    session_id: str
    answer: str
    intent: str
    order_id: str | None = None
    citations: list[Citation] = []
    proposed_action: ProposedAction | None = None
    ticket_id: str | None = None
    trace: list[TraceStep] = []
    cached: bool = False
    latency_ms: float


class Ticket(BaseModel):
    id: str
    session_id: str
    question: str
    intent: str
    order_id: str | None = None
    status: str
    created_at: datetime


class HealthResponse(BaseModel):
    status: str
    embedding_backend: str
    llm_provider: str
    persistent_database: bool
    redis_enabled: bool


class EvaluationSummary(BaseModel):
    generated_at: str
    cases: int
    k: int
    results: list[dict[str, Any]]

