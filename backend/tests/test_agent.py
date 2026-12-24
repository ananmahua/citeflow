import asyncio
from pathlib import Path

from app.agent import CiteFlowAgent
from app.config import Settings
from app.data_loader import load_chunks, load_orders
from app.llm import DeterministicAnswerModel
from app.retrieval import HashEmbeddingBackend, RetrievalService
from app.runtime import Runtime
from app.schemas import ChatRequest

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def build_agent() -> CiteFlowAgent:
    retrieval = RetrievalService(load_chunks(DATA_DIR), HashEmbeddingBackend())
    return CiteFlowAgent(retrieval, DeterministicAnswerModel(), load_orders(DATA_DIR))


def test_known_order_uses_read_only_tool_and_cites_policy() -> None:
    result = build_agent().invoke("订单 A1001 的耳机可以无理由退货吗？")
    operations = [step["operation"] for step in result["trace"]]
    assert "read_only_tool" in operations
    assert result["order"]["order_id"] == "A1001"
    assert result["citations"]
    assert result["proposed_action"] is None


def test_missing_order_suggests_ticket_without_creating_it() -> None:
    result = build_agent().invoke("订单 A9999 可以退款吗")
    assert result["order_error"] == "order_not_found"
    assert result["proposed_action"]["type"] == "create_ticket"


def test_unknown_policy_has_no_fake_citation() -> None:
    result = build_agent().invoke("请转人工客服处理")
    assert result["citations"] == []
    assert result["proposed_action"]["type"] == "create_ticket"


def test_ticket_requires_confirmation_and_is_idempotent() -> None:
    async def scenario() -> None:
        settings = Settings(
            data_dir=DATA_DIR,
            embedding_backend="hash",
            llm_provider="deterministic",
            database_url=None,
            redis_url=None,
            min_relevance=100.0,
        )
        runtime = Runtime(settings)
        await runtime.initialize()
        proposal = await runtime.chat(ChatRequest(question="请转人工客服处理"))
        assert proposal.proposed_action
        assert await runtime.list_tickets() == []

        first = await runtime.chat(
            ChatRequest(question="请转人工客服处理", confirm_create_ticket=True)
        )
        second = await runtime.chat(
            ChatRequest(question="请转人工客服处理", confirm_create_ticket=True)
        )
        tickets = await runtime.list_tickets()
        assert first.ticket_id == second.ticket_id
        assert len(tickets) == 1
        await runtime.close()

    asyncio.run(scenario())

