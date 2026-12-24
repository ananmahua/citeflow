from pathlib import Path

from app.data_loader import load_chunks
from app.retrieval import HashEmbeddingBackend, RetrievalService

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def service() -> RetrievalService:
    return RetrievalService(load_chunks(DATA_DIR), HashEmbeddingBackend())


def test_lexical_search_finds_customized_product_policy() -> None:
    hits = service().search("刻字定制商品可以无理由退货吗", mode="lexical")
    assert hits[0].chunk.document_id == "returns"
    assert "定制" in hits[0].chunk.title or "定制" in hits[0].chunk.text


def test_hybrid_search_finds_lost_parcel_policy() -> None:
    hits = service().search("快递显示签收但是我没有收到", mode="hybrid")
    assert hits[0].chunk.document_id == "logistics"
    assert "签收" in hits[0].chunk.text


def test_search_is_deterministic() -> None:
    first = service().search("发票抬头写错了怎么换开")
    second = service().search("发票抬头写错了怎么换开")
    assert [hit.chunk.id for hit in first] == [hit.chunk.id for hit in second]

