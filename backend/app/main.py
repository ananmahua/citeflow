from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings
from app.runtime import Runtime
from app.schemas import ChatRequest, ChatResponse, HealthResponse, Ticket


def create_app(settings: Settings | None = None) -> FastAPI:
    configured_settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        runtime = Runtime(configured_settings)
        await runtime.initialize()
        app.state.runtime = runtime
        try:
            yield
        finally:
            await runtime.close()

    app = FastAPI(
        title="CiteFlow API",
        version="0.1.0",
        description="可溯源的客服检索与 Agent 服务；演示数据均为合成数据。",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health", response_model=HealthResponse)
    async def health(request: Request) -> HealthResponse:
        return request.app.state.runtime.health()

    @app.get("/api/documents")
    async def documents(request: Request) -> list[dict[str, Any]]:
        return request.app.state.runtime.list_documents()

    @app.post("/api/chat", response_model=ChatResponse)
    async def chat(payload: ChatRequest, request: Request) -> ChatResponse:
        return await request.app.state.runtime.chat(payload)

    @app.get("/api/tickets", response_model=list[Ticket])
    async def tickets(request: Request) -> list[Ticket]:
        return await request.app.state.runtime.list_tickets()

    @app.get("/api/evaluation")
    async def evaluation() -> dict[str, Any]:
        summary_path = Path(__file__).resolve().parents[1] / "evaluation" / "summary.json"
        if not summary_path.exists():
            return {"available": False, "message": "请先运行 evaluation/run_eval.py"}
        import json

        return {"available": True, "summary": json.loads(summary_path.read_text(encoding="utf-8"))}

    return app


app = create_app()

