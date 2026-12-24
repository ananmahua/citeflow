from app.llm import detect_intent, expand_query, extract_order_id


def test_extracts_order_id_case_insensitively() -> None:
    assert extract_order_id("订单 a1001 的耳机可以退货吗") == "A1001"


def test_detects_refund_intent_and_expands_query() -> None:
    question = "耳机可以退款吗"
    intent = detect_intent(question)
    expanded = expand_query(question, intent)
    assert intent == "refund_return"
    assert "商品完好" in expanded


def test_detects_human_intent() -> None:
    assert detect_intent("请转人工客服") == "human"


def test_mentioning_assistant_does_not_mean_human_handoff() -> None:
    assert detect_intent("客服助手能看到我的完整手机号吗") == "general"

