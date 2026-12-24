from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agent import CiteFlowAgent  # noqa: E402
from app.data_loader import load_chunks, load_orders  # noqa: E402
from app.llm import DeterministicAnswerModel  # noqa: E402
from app.retrieval import (  # noqa: E402
    FastEmbedBackend,
    HashEmbeddingBackend,
    RetrievalService,
)


def document_ranking(hits: list[Any]) -> list[str]:
    ranking: list[str] = []
    for hit in hits:
        if hit.chunk.document_id not in ranking:
            ranking.append(hit.chunk.document_id)
    return ranking


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare lexical, vector, and hybrid retrieval.")
    parser.add_argument("--embedding", choices=("hash", "fastembed"), default="hash")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument(
        "--model", default="BAAI/bge-small-zh-v1.5", help="fastembed model name"
    )
    args = parser.parse_args()

    data_dir = BACKEND_DIR / "data"
    cases = json.loads((BACKEND_DIR / "evaluation" / "cases.json").read_text(encoding="utf-8"))
    chunks = load_chunks(data_dir)
    embedding = (
        HashEmbeddingBackend(384)
        if args.embedding == "hash"
        else FastEmbedBackend(args.model)
    )
    retrieval = RetrievalService(chunks, embedding)

    retrieval_cases = [case for case in cases if case["expected_doc"]]
    metrics: dict[str, dict[str, float | int]] = {}
    per_mode: dict[str, list[dict[str, Any]]] = {}
    for mode in ("lexical", "vector", "hybrid"):
        recall_hits = 0
        reciprocal_rank_sum = 0.0
        details: list[dict[str, Any]] = []
        for case in retrieval_cases:
            hits = retrieval.search(case["query"], limit=args.k, mode=mode)
            documents = document_ranking(hits)
            expected = case["expected_doc"]
            rank = documents.index(expected) + 1 if expected in documents else None
            recall_hits += int(rank is not None)
            reciprocal_rank_sum += 1.0 / rank if rank else 0.0
            details.append(
                {
                    "id": case["id"],
                    "expected": expected,
                    "rank": rank,
                    "returned": documents,
                }
            )
        count = len(retrieval_cases)
        metrics[mode] = {
            "recall_at_k": round(recall_hits / count, 4),
            "mrr_at_k": round(reciprocal_rank_sum / count, 4),
            "correct_cases": recall_hits,
            "evaluated_cases": count,
        }
        per_mode[mode] = details

    agent = CiteFlowAgent(
        retrieval,
        DeterministicAnswerModel(),
        load_orders(data_dir),
        top_k=args.k,
        min_relevance=0.22,
    )
    tool_correct = 0
    citation_eligible = 0
    citation_covered = 0
    action_cases: list[dict[str, Any]] = []
    for case in cases:
        result = agent.invoke(case["query"])
        extracted_order = result.get("order_id")
        tool_ok = extracted_order == case["expected_order"]
        action_ok = bool(result.get("proposed_action")) == case["expect_action"]
        tool_correct += int(tool_ok and action_ok)
        if case["should_cite"]:
            citation_eligible += 1
            citation_covered += int(bool(result.get("citations")))
        action_cases.append(
            {
                "id": case["id"],
                "order_ok": tool_ok,
                "action_ok": action_ok,
                "citations": len(result.get("citations", [])),
            }
        )

    report = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "embedding_backend": embedding.name,
        "model": args.model if args.embedding == "fastembed" else None,
        "top_k": args.k,
        "corpus": {
            "documents": len({chunk.document_id for chunk in chunks}),
            "chunks": len(chunks),
        },
        "cases": len(cases),
        "retrieval": {
            "evaluated_cases": len(retrieval_cases),
            "metric_level": "document",
            "scores": metrics,
        },
        "workflow": {
            "tool_and_action_routing_accuracy": round(tool_correct / len(cases), 4),
            "citation_coverage": round(citation_covered / max(citation_eligible, 1), 4),
            "citation_eligible_cases": citation_eligible,
            "citation_covered_cases": citation_covered,
        },
        "failures": {
            mode: [item for item in details if item["rank"] is None]
            for mode, details in per_mode.items()
        },
        "case_details": {"retrieval": per_mode, "workflow": action_cases},
        "notes": [
            "指标在固定合成测试集上计算，不能外推到真实业务流量。",
            "事实类问题以预期来源文档为相关性标签，未评价答案措辞质量。",
            "hash 后端只用于测试流程，不代表语义向量模型效果。",
        ],
    }
    output_path = BACKEND_DIR / "evaluation" / "summary.json"
    output_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(f"backend={embedding.name} cases={len(cases)} k={args.k}")
    for mode in ("lexical", "vector", "hybrid"):
        score = metrics[mode]
        print(
            f"{mode:8s} Recall@{args.k}={score['recall_at_k']:.4f} "
            f"MRR@{args.k}={score['mrr_at_k']:.4f} "
            f"({score['correct_cases']}/{score['evaluated_cases']})"
        )
    print(json.dumps(report["workflow"], ensure_ascii=False))
    print(f"report={output_path}")


if __name__ == "__main__":
    main()
