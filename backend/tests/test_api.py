from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def test_chat_api_returns_answer_citations_and_trace() -> None:
    settings = Settings(
        data_dir=DATA_DIR,
        embedding_backend="hash",
        llm_provider="deterministic",
        database_url=None,
        redis_url=None,
    )
    with TestClient(create_app(settings)) as client:
        response = client.post(
            "/api/chat",
            json={"question": "订单 A1001 的耳机可以无理由退货吗？", "session_id": "api-test"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["order_id"] == "A1001"
    assert payload["citations"]
    assert payload["answer"]
    assert [step["node"] for step in payload["trace"]] == [
        "understand",
        "retrieve",
        "lookup_order",
        "generate",
    ]


def test_confirmed_ticket_api_is_idempotent() -> None:
    settings = Settings(
        data_dir=DATA_DIR,
        embedding_backend="hash",
        llm_provider="deterministic",
        database_url=None,
        redis_url=None,
        min_relevance=100.0,
    )
    with TestClient(create_app(settings)) as client:
        question = "请帮我转人工客服处理。"
        proposal = client.post(
            "/api/chat", json={"question": question, "session_id": "ticket-test"}
        ).json()
        assert proposal["proposed_action"]["type"] == "create_ticket"
        assert client.get("/api/tickets").json() == []

        confirmation = {
            "question": question,
            "session_id": "ticket-test",
            "confirm_create_ticket": True,
        }
        first = client.post("/api/chat", json=confirmation).json()
        second = client.post("/api/chat", json=confirmation).json()
        tickets = client.get("/api/tickets").json()

    assert first["ticket_id"]
    assert first["ticket_id"] == second["ticket_id"]
    assert len(tickets) == 1
    assert tickets[0]["status"] == "open"


def test_chat_api_rejects_empty_question() -> None:
    settings = Settings(
        data_dir=DATA_DIR,
        embedding_backend="hash",
        llm_provider="deterministic",
        database_url=None,
        redis_url=None,
    )
    with TestClient(create_app(settings)) as client:
        response = client.post("/api/chat", json={"question": "", "session_id": "invalid"})

    assert response.status_code == 422
