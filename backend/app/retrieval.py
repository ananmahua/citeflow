from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass
from typing import Protocol

import numpy as np
from rank_bm25 import BM25Okapi

from app.data_loader import KnowledgeChunk

_ASCII_WORD = re.compile(r"[a-z0-9_]+")
_CJK_RUN = re.compile(r"[\u3400-\u9fff]+")


def tokenize(text: str) -> list[str]:
    """Tokenize Chinese text without requiring a corpus-specific tokenizer."""
    normalized = text.lower().strip()
    tokens = _ASCII_WORD.findall(normalized)
    for run in _CJK_RUN.findall(normalized):
        tokens.extend(run)
        tokens.extend(run[index : index + 2] for index in range(len(run) - 1))
    return tokens or [normalized]


class EmbeddingBackend(Protocol):
    name: str
    dimension: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashEmbeddingBackend:
    """Small deterministic backend for tests; it is not a semantic model."""

    name = "hash-test-only"

    def __init__(self, dimension: int = 384) -> None:
        self.dimension = dimension

    def embed(self, texts: list[str]) -> list[list[float]]:
        matrix = np.zeros((len(texts), self.dimension), dtype=np.float32)
        for row, text in enumerate(texts):
            for token in tokenize(text):
                bucket = int.from_bytes(
                    hashlib.blake2b(token.encode("utf-8"), digest_size=4).digest(), "big"
                ) % self.dimension
                matrix[row, bucket] += 1.0
            norm = float(np.linalg.norm(matrix[row]))
            if norm:
                matrix[row] /= norm
        return matrix.tolist()


class FastEmbedBackend:
    """Real multilingual embeddings, loaded lazily so tests stay offline."""

    name = "fastembed"

    def __init__(self, model_name: str) -> None:
        try:
            from fastembed import TextEmbedding
        except ImportError as exc:  # pragma: no cover - depends on optional installation
            raise RuntimeError("Install fastembed to use semantic retrieval") from exc
        self._model = TextEmbedding(model_name=model_name)
        self.dimension = len(self.embed(["dimension probe"])[0])

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [list(map(float, vector)) for vector in self._model.embed(texts)]


@dataclass(frozen=True, slots=True)
class RetrievalHit:
    chunk: KnowledgeChunk
    score: float
    lexical_score: float
    vector_score: float
    lexical_rank: int | None
    vector_rank: int | None

    def as_dict(self) -> dict[str, object]:
        return {
            "chunk_id": self.chunk.id,
            "document_id": self.chunk.document_id,
            "title": self.chunk.title,
            "text": self.chunk.text,
            "score": round(self.score, 6),
            "lexical_score": round(self.lexical_score, 6),
            "vector_score": round(self.vector_score, 6),
            "lexical_rank": self.lexical_rank,
            "vector_rank": self.vector_rank,
        }


class RetrievalService:
    def __init__(
        self,
        chunks: list[KnowledgeChunk],
        embedding_backend: EmbeddingBackend,
        *,
        rrf_k: int = 60,
    ) -> None:
        if not chunks:
            raise ValueError("At least one chunk is required")
        self.chunks = chunks
        self.embedding_backend = embedding_backend
        self.rrf_k = rrf_k
        self._tokenized = [tokenize(f"{chunk.title} {chunk.text}") for chunk in chunks]
        self._bm25 = BM25Okapi(self._tokenized)
        self._vectors = np.asarray(
            embedding_backend.embed([f"{chunk.title} {chunk.text}" for chunk in chunks]),
            dtype=np.float32,
        )

    def _json_candidates(self, limit: int, mode: str) -> list[dict[str, object]]:
        if mode not in {"lexical", "vector", "hybrid"}:
            raise ValueError(f"Unknown retrieval mode: {mode}")
        return [hit.as_dict() for hit in self.search("__evaluation_corpus__", limit, mode=mode)]

    def search(
        self,
        query: str,
        limit: int = 5,
        *,
        mode: str = "hybrid",
        candidate_k: int | None = None,
    ) -> list[RetrievalHit]:
        if mode not in {"lexical", "vector", "hybrid"}:
            raise ValueError(f"Unknown retrieval mode: {mode}")
        candidate_k = min(candidate_k or max(limit * 2, 12), len(self.chunks))
        query_tokens = tokenize(query)
        lexical = np.asarray(self._bm25.get_scores(query_tokens), dtype=np.float32)
        query_vector = np.asarray(self.embedding_backend.embed([query])[0], dtype=np.float32)
        vector_scores = self._vectors @ query_vector

        lexical_order = list(np.argsort(-lexical)[:candidate_k])
        vector_order = list(np.argsort(-vector_scores)[:candidate_k])
        lexical_rank = {int(index): rank for rank, index in enumerate(lexical_order, start=1)}
        vector_rank = {int(index): rank for rank, index in enumerate(vector_order, start=1)}

        candidates = set(lexical_order) | set(vector_order)
        hits: list[RetrievalHit] = []
        query_terms = set(query_tokens)
        for raw_index in candidates:
            index = int(raw_index)
            chunk = self.chunks[index]
            l_rank = lexical_rank.get(index)
            v_rank = vector_rank.get(index)
            rrf = 0.0
            if l_rank is not None:
                rrf += 1.0 / (self.rrf_k + l_rank)
            if v_rank is not None:
                rrf += 1.0 / (self.rrf_k + v_rank)

            if mode == "lexical":
                score = float(lexical[index])
            elif mode == "vector":
                score = float(vector_scores[index])
            else:
                # The tiny coverage component breaks near-ties in RRF without hiding its scale.
                chunk_terms = set(tokenize(f"{chunk.title} {chunk.text}"))
                coverage = len(query_terms & chunk_terms) / max(len(query_terms), 1)
                score = rrf + coverage * 1e-4

            hits.append(
                RetrievalHit(
                    chunk=chunk,
                    score=score,
                    lexical_score=float(lexical[index]),
                    vector_score=float(vector_scores[index]),
                    lexical_rank=l_rank,
                    vector_rank=v_rank,
                )
            )
        hits.sort(key=lambda hit: (-hit.score, hit.chunk.id))
        return hits[:limit]


def relevance_is_sufficient(hits: list[RetrievalHit], threshold: float) -> bool:
    if not hits:
        return False
    best = hits[0]
    return best.lexical_score >= 1.0 or best.vector_score >= threshold


def timed_search(
    service: RetrievalService, query: str, limit: int
) -> tuple[list[RetrievalHit], float]:
    started = time.perf_counter()
    hits = service.search(query, limit=limit)
    return hits, (time.perf_counter() - started) * 1000

