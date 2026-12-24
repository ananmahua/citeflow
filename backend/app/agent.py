from __future__ import annotations

import time
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from app.llm import (
    AnswerModel,
    detect_intent,
    expand_query,
    extract_order_id,
)
from app.retrieval import RetrievalService, relevance_is_sufficient


class AgentState(TypedDict, total=False):
    question: str
    intent: str
    order_id: str | None
    rewritten_query: str
    evidence: list[dict[str, Any]]
    citations: list[dict[str, Any]]
    order: dict[str, str] | None
    order_error: str | None
    answer: str
    proposed_action: dict[str, Any] | None
    trace: list[dict[str, Any]]


def _append_trace(
    state: AgentState,
    node: str,
    operation: str,
    detail: str,
    started: float,
) -> list[dict[str, Any]]:
    trace = list(state.get("trace", []))
    trace.append(
        {
            "node": node,
            "operation": operation,
            "detail": detail,
            "duration_ms": round((time.perf_counter() - started) * 1000, 3),
        }
    )
    return trace


class CiteFlowAgent:
    def __init__(
        self,
        retrieval: RetrievalService,
        answer_model: AnswerModel,
        orders: dict[str, dict[str, str]],
        *,
        top_k: int = 5,
        min_relevance: float = 0.22,
    ) -> None:
        self.retrieval = retrieval
        self.answer_model = answer_model
        self.orders = {key.upper(): value for key, value in orders.items()}
        self.top_k = top_k
        self.min_relevance = min_relevance
        self.graph = self._build_graph()

    def _build_graph(self) -> Any:
        builder = StateGraph(AgentState)
        builder.add_node("understand", self._understand)
        builder.add_node("retrieve", self._retrieve)
        builder.add_node("lookup_order", self._lookup_order)
        builder.add_node("generate", self._generate)
        builder.add_edge(START, "understand")
        builder.add_edge("understand", "retrieve")
        builder.add_conditional_edges(
            "retrieve",
            self._route_after_retrieval,
            {"lookup_order": "lookup_order", "generate": "generate"},
        )
        builder.add_edge("lookup_order", "generate")
        builder.add_edge("generate", END)
        return builder.compile()

    def _understand(self, state: AgentState) -> AgentState:
        started = time.perf_counter()
        question = state["question"].strip()
        intent = detect_intent(question)
        order_id = extract_order_id(question)
        rewritten = expand_query(question, intent)
        return {
            "intent": intent,
            "order_id": order_id,
            "rewritten_query": rewritten,
            "trace": _append_trace(
                state,
                "understand",
                "query_understanding",
                f"识别意图为 {intent}，"
                + (f"订单号为 {order_id}" if order_id else "未发现订单号"),
                started,
            ),
        }

    def _retrieve(self, state: AgentState) -> AgentState:
        started = time.perf_counter()
        if state.get("intent") == "human":
            return {
                "evidence": [],
                "citations": [],
                "trace": _append_trace(
                    state,
                    "retrieve",
                    "hybrid_retrieval",
                    "明确要求人工处理，跳过政策检索以避免无关引用",
                    started,
                ),
            }
        hits = self.retrieval.search(state["rewritten_query"], limit=self.top_k)
        sufficient = relevance_is_sufficient(hits, self.min_relevance)
        retained = hits if sufficient else []
        evidence = [hit.as_dict() for hit in retained]
        citations = [
            {
                "chunk_id": hit.chunk.id,
                "document_id": hit.chunk.document_id,
                "title": hit.chunk.title,
                "snippet": hit.chunk.text,
                "score": round(hit.score, 6),
            }
            for hit in retained
        ]
        detail = (
            f"召回 {len(hits)} 个片段，保留 {len(retained)} 个"
            + (f"，最高分 {hits[0].score:.4f}" if hits else "")
            + ("" if sufficient else "，证据不足")
        )
        return {
            "evidence": evidence,
            "citations": citations,
            "trace": _append_trace(state, "retrieve", "hybrid_retrieval", detail, started),
        }

    @staticmethod
    def _route_after_retrieval(state: AgentState) -> Literal["lookup_order", "generate"]:
        return "lookup_order" if state.get("order_id") else "generate"

    def _lookup_order(self, state: AgentState) -> AgentState:
        started = time.perf_counter()
        order_id = state.get("order_id")
        order = self.orders.get(order_id or "")
        if order:
            detail = f"只读查询订单 {order_id} 成功"
            error = None
        else:
            detail = f"订单 {order_id} 不存在，未执行任何写操作"
            error = "order_not_found"
        return {
            "order": order,
            "order_error": error,
            "trace": _append_trace(state, "lookup_order", "read_only_tool", detail, started),
        }

    def _generate(self, state: AgentState) -> AgentState:
        started = time.perf_counter()
        evidence = state.get("evidence", [])
        order = state.get("order")
        order_error = state.get("order_error")
        answer = self.answer_model.answer(state["question"], evidence, order)

        if order_error:
            answer += (
                f" 知识库中也没有可查询的订单 {state.get('order_id')}，"
                "建议核对订单号或转人工。"
            )
        insufficient = not evidence
        explicit_human = state.get("intent") == "human"
        missing_order = order_error == "order_not_found" and state.get("intent") == "refund_return"
        proposed_action = None
        if insufficient or explicit_human or missing_order:
            reason = (
                "知识依据不足，需要人工核实"
                if insufficient or missing_order
                else "用户明确要求人工处理"
            )
            proposed_action = {"type": "create_ticket", "reason": reason}
            if not answer.endswith("核实。"):
                answer += f" 可以创建人工工单继续处理：{reason}。"
        return {
            "answer": answer,
            "proposed_action": proposed_action,
            "trace": _append_trace(
                state,
                "generate",
                "grounded_generation",
                f"使用 {self.answer_model.name} 生成回答，"
                + ("提出待确认工单" if proposed_action else "未提出写操作"),
                started,
            ),
        }

    def invoke(self, question: str) -> AgentState:
        return self.graph.invoke({"question": question, "trace": []})

