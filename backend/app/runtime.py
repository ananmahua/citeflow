from __future__ import annotations

import asyncio
import hashlib
import json
import time
from typing import Any

from app.agent import CiteFlowAgent
from app.config import Settings
from app.data_loader import KnowledgeChunk, load_chunks, load_orders
from app.llm import build_answer_model
from app.repositories import ChatCache, InMemoryTicketStore, MySqlTicketStore
from app.retrieval import FastEmbedBackend, HashEmbeddingBackend, RetrievalService
from app.schemas import (
    ChatRequest,
    ChatResponse,
    HealthResponse,
    ProposedAction,
    Ticket,
    TraceStep,
)


class Runtime:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.chunks: list[KnowledgeChunk] = load_chunks(settings.data_dir)
        if settings.embedding_backend == "hash":
            embedding = HashEmbeddingBackend(settings.vector_dimension)
        elif settings.embedding_backend == "fastembed":
            embedding = FastEmbedBackend(settings.fastembed_model)
        else:
            raise ValueError(f"Unsupported EMBEDDING_BACKEND: {settings.embedding_backend}")

        retrieval = RetrievalService(self.chunks, embedding, rrf_k=settings.rrf_k)
        answer_model = build_answer_model(
            settings.llm_provider, settings.ollama_base_url, settings.ollama_model
        )
        self.agent = CiteFlowAgent(
            retrieval,
            answer_model,
            load_orders(settings.data_dir),
            top_k=settings.retrieval_k,
            min_relevance=settings.min_relevance,
        )
        self.store = (
            MySqlTicketStore(settings.database_url)
            if settings.database_url
            else InMemoryTicketStore()
        )
        self.cache = ChatCache(settings.redis_url, settings.cache_ttl_seconds)
        self.embedding_name = embedding.name

    async def initialize(self) -> None:
        await self.store.initialize()
        await self.cache.initialize()

    async def close(self) -> None:
        await self.cache.close()
        close = getattr(self.store, "close", None)
        if close:
            await close()

    def health(self) -> HealthResponse:
        return HealthResponse(
            status="ok",
            embedding_backend=self.embedding_name,
            llm_provider=self.settings.llm_provider,
            persistent_database=bool(self.settings.database_url),
            redis_enabled=self.cache.enabled,
        )

    def _cache_key(self, request: ChatRequest) -> str:
        corpus = "\n".join(f"{chunk.id}:{chunk.text}" for chunk in self.chunks)
        fingerprint = hashlib.sha256(corpus.encode("utf-8")).hexdigest()[:12]
        material = (
            f"{request.session_id}|{request.question.strip()}|"
            f"{self.embedding_name}|{self.settings.llm_provider}|{fingerprint}"
        )
        return "citeflow:chat:" + hashlib.sha256(material.encode("utf-8")).hexdigest()

    async def chat(self, request: ChatRequest) -> ChatResponse:
        started = time.perf_counter()
        cache_key = self._cache_key(request)
        if not request.confirm_create_ticket:
            cached = await self.cache.get(cache_key)
            if cached:
                cached["session_id"] = request.session_id
                cached["cached"] = True
                cached["latency_ms"] = round((time.perf_counter() - started) * 1000, 3)
                return ChatResponse.model_validate(cached)

        state = await asyncio.to_thread(self.agent.invoke, request.question.strip())
        action_data = state.get("proposed_action")
        proposed_action = ProposedAction(**action_data) if action_data else None
        citation_data = state.get("citations", [])

        response = ChatResponse(
            session_id=request.session_id,
            answer=state["answer"],
            intent=state["intent"],
            order_id=state.get("order_id"),
            citations=citation_data,
            proposed_action=proposed_action,
            trace=state.get("trace", []),
            cached=False,
            latency_ms=0,
        )

        if request.confirm_create_ticket and proposed_action:
            ticket = await self.store.create(
                session_id=request.session_id,
                question=request.question.strip(),
                intent=response.intent,
                order_id=response.order_id,
            )
            response.ticket_id = ticket.id
            response.answer += f" 已获确认并创建人工工单 {ticket.id[:8]}。"
            response.trace.append(
                TraceStep(
                    node="confirm_ticket",
                    operation="confirmed_write_tool",
                    detail="仅在显式确认后写入工单；同一会话的相同未结问题复用原工单",
                    duration_ms=0,
                )
            )
        elif request.confirm_create_ticket and not proposed_action:
            response.answer += " 当前问题不需要创建工单，因此没有写入任何记录。"

        response.latency_ms = round((time.perf_counter() - started) * 1000, 3)
        if not request.confirm_create_ticket:
            await self.cache.set(cache_key, response.model_dump(exclude={"cached"}))
        return response

    async def list_tickets(self) -> list[Ticket]:
        return await self.store.list_tickets()

    def list_documents(self) -> list[dict[str, Any]]:
        return [
            {
                "chunk_id": chunk.id,
                "document_id": chunk.document_id,
                "title": chunk.title,
                "category": chunk.category,
                "text": chunk.text,
            }
            for chunk in self.chunks
        ]


def cached_response_to_json(response: ChatResponse) -> str:
    return json.dumps(response.model_dump(exclude={"cached", "latency_ms"}), ensure_ascii=False)

