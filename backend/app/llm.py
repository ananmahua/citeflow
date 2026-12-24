from __future__ import annotations

import json
import re
from typing import Protocol

import httpx


class AnswerModel(Protocol):
    name: str

    def answer(
        self,
        question: str,
        evidence: list[dict[str, object]],
        order: dict[str, str] | None,
    ) -> str: ...


class DeterministicAnswerModel:
    """Grounded response builder used for tests and model-free demos."""

    name = "deterministic"

    def answer(
        self,
        question: str,
        evidence: list[dict[str, object]],
        order: dict[str, str] | None,
    ) -> str:
        if not evidence:
            return "现有知识库中的依据不足，我不能可靠回答。可以为你创建人工工单继续核实。"

        parts: list[str] = []
        if order:
            parts.append(
                f"订单 {order['order_id']} 显示商品为“{order['product']}”，"
                f"当前状态为“{order['status']}”，签收日期为 {order['delivered_at']}。"
            )
        first = evidence[0]
        parts.append(f"根据《{first['title']}》，{first['text']} [1]")
        if len(evidence) > 1:
            second = evidence[1]
            parts.append(f"补充依据是《{second['title']}》：{second['text']} [2]")
        return "".join(parts)


class OllamaAnswerModel:
    """Generate through an Ollama OpenAI-compatible chat endpoint."""

    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout: float = 90.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def answer(
        self,
        question: str,
        evidence: list[dict[str, object]],
        order: dict[str, str] | None,
    ) -> str:
        context = "\n".join(
            f"[{index}] {item['title']}：{item['text']}"
            for index, item in enumerate(evidence, start=1)
        )
        order_text = json.dumps(order, ensure_ascii=False) if order else "未查询订单"
        prompt = (
            "你是客服助手。只能使用给出的依据和订单工具结果，不得编造政策。"
            "每个政策结论后标注对应编号，如 [1]。依据不足时明确说无法确认并建议人工工单。\n"
            f"问题：{question}\n依据：\n{context or '无'}\n订单：{order_text}"
        )
        response = httpx.post(
            f"{self.base_url}/api/chat",
            json={
                "model": self.model,
                "stream": False,
                "messages": [
                    {"role": "system", "content": "回答简洁、准确，明确区分政策依据与订单事实。"},
                    {"role": "user", "content": prompt},
                ],
                "options": {"temperature": 0},
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        return str(response.json()["message"]["content"]).strip()


def build_answer_model(provider: str, base_url: str, model: str) -> AnswerModel:
    if provider == "deterministic":
        return DeterministicAnswerModel()
    if provider == "ollama":
        return OllamaAnswerModel(base_url, model)
    raise ValueError(f"Unsupported LLM_PROVIDER: {provider}")


def extract_order_id(text: str) -> str | None:
    match = re.search(r"\b([A-Za-z]\d{4,8})\b", text)
    return match.group(1).upper() if match else None


def detect_intent(text: str) -> str:
    lowered = text.lower()
    intents = {
        "refund_return": ("退", "退款", "退货", "换货"),
        "logistics": ("物流", "快递", "配送", "签收", "没收到"),
        "invoice": ("发票", "开票"),
        "warranty": ("保修", "维修", "故障", "坏了"),
        "human": ("人工客服", "人工坐席", "转人工", "接人工", "投诉"),
    }
    for intent, keywords in intents.items():
        if any(keyword in lowered for keyword in keywords):
            return intent
    return "general"


def expand_query(question: str, intent: str) -> str:
    synonyms = {
        "refund_return": "退货 退款 换货 签收 商品完好 个人原因 质量问题",
        "logistics": "物流 快递 配送 签收 延迟 丢件",
        "invoice": "发票 开票 抬头 税号 换开",
        "warranty": "保修 质保 维修 故障 非人为损坏",
        "human": "人工客服 工单 升级处理",
    }
    return f"{question} {synonyms.get(intent, '政策 说明 处理 流程')}".strip()

