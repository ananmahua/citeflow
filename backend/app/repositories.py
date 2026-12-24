from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from redis.asyncio import Redis
from sqlalchemy import Column, DateTime, MetaData, String, Table, select
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.schemas import Ticket

metadata = MetaData()
tickets_table = Table(
    "tickets",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("session_id", String(80), nullable=False, index=True),
    Column("question", String(1000), nullable=False),
    Column("intent", String(40), nullable=False),
    Column("order_id", String(20), nullable=True),
    Column("status", String(20), nullable=False),
    Column("created_at", DateTime, nullable=False),
)


class InMemoryTicketStore:
    def __init__(self) -> None:
        self._tickets: dict[str, Ticket] = {}
        self._lock = asyncio.Lock()

    async def initialize(self) -> None:
        return None

    async def list_tickets(self) -> list[Ticket]:
        return sorted(self._tickets.values(), key=lambda ticket: ticket.created_at, reverse=True)

    async def find_open(self, session_id: str, question: str) -> Ticket | None:
        for ticket in self._tickets.values():
            if (
                ticket.session_id == session_id
                and ticket.question == question
                and ticket.status == "open"
            ):
                return ticket
        return None

    async def create(
        self, session_id: str, question: str, intent: str, order_id: str | None
    ) -> Ticket:
        async with self._lock:
            existing = await self.find_open(session_id, question)
            if existing:
                return existing
            ticket = Ticket(
                id=str(uuid.uuid4()),
                session_id=session_id,
                question=question,
                intent=intent,
                order_id=order_id,
                status="open",
                created_at=datetime.now(UTC),
            )
            self._tickets[ticket.id] = ticket
            return ticket


class MySqlTicketStore:
    def __init__(self, database_url: str) -> None:
        self.engine: AsyncEngine = create_async_engine(database_url, pool_pre_ping=True)

    async def initialize(self) -> None:
        async with self.engine.begin() as connection:
            await connection.run_sync(metadata.create_all)

    async def list_tickets(self) -> list[Ticket]:
        statement = select(tickets_table).order_by(tickets_table.c.created_at.desc())
        async with self.engine.connect() as connection:
            rows = (await connection.execute(statement)).mappings().all()
        return [Ticket(**dict(row)) for row in rows]

    async def find_open(self, session_id: str, question: str) -> Ticket | None:
        statement = select(tickets_table).where(
            tickets_table.c.session_id == session_id,
            tickets_table.c.question == question,
            tickets_table.c.status == "open",
        )
        async with self.engine.connect() as connection:
            row = (await connection.execute(statement)).mappings().first()
        return Ticket(**dict(row)) if row else None

    async def create(
        self, session_id: str, question: str, intent: str, order_id: str | None
    ) -> Ticket:
        existing = await self.find_open(session_id, question)
        if existing:
            return existing
        ticket = Ticket(
            id=str(uuid.uuid4()),
            session_id=session_id,
            question=question,
            intent=intent,
            order_id=order_id,
            status="open",
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
        async with self.engine.begin() as connection:
            await connection.execute(tickets_table.insert().values(**ticket.model_dump()))
        return ticket

    async def close(self) -> None:
        await self.engine.dispose()


class ChatCache:
    def __init__(self, redis_url: str | None, ttl_seconds: int = 300) -> None:
        self._url = redis_url
        self._client: Redis | None = None
        self.ttl_seconds = ttl_seconds

    @property
    def enabled(self) -> bool:
        return self._client is not None

    async def initialize(self) -> None:
        if not self._url:
            return
        client = Redis.from_url(self._url, decode_responses=True)
        await client.ping()
        self._client = client

    async def get(self, key: str) -> dict[str, Any] | None:
        if not self._client:
            return None
        value = await self._client.get(key)
        return json.loads(value) if value else None

    async def set(self, key: str, value: dict[str, Any]) -> None:
        if self._client:
            await self._client.set(key, json.dumps(value, ensure_ascii=False), ex=self.ttl_seconds)

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()

