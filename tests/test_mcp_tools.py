"""MCP tools: статус, відсутнє замовлення, валідація і повернення."""

from mcp_server import (
    check_order_status_data,
    check_payment_data,
    process_refund_data,
    reset_store,
    search_faq_data,
)
import json


def _load(raw: str) -> dict:
    return json.loads(raw)


def test_check_order_status_known_order():
    payload = _load(check_order_status_data("ORD-12345"))
    assert payload["status"] == "ok"
    assert payload["data"]["status"] == "shipped"
    assert payload["data"]["tracking"] == "UA123"


def test_check_order_status_unknown_order():
    payload = _load(check_order_status_data("ORD-00000"))
    assert payload["status"] == "error"
    assert "not found" in payload["error"]


def test_invalid_order_id_is_rejected():
    payload = _load(check_order_status_data("12345"))
    assert payload["status"] == "error"
    assert "ORD-XXXXX" in payload["error"]


def test_search_faq_finds_refund_article():
    payload = _load(search_faq_data("повернення коштів"))
    assert payload["status"] == "ok"
    ids = [item["id"] for item in payload["data"]["results"]]
    assert "faq-refund" in ids


def test_process_refund_changes_mock_state():
    first = _load(process_refund_data("ORD-12345", "затримка доставки"))
    assert first["status"] == "ok"
    assert first["data"]["refund_id"] == "REF-ORD-12345"
    status = _load(check_order_status_data("ORD-12345"))
    assert status["data"]["refunded"] is True
    payment = _load(check_payment_data("PAY-12345"))
    assert payment["data"]["status"] == "refunded"
    second = _load(process_refund_data("ORD-12345", "повтор"))
    assert second["status"] == "error"
    reset_store()
