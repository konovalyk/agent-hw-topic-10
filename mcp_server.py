"""FastMCP-сервер підтримки e-commerce: статус, оплата, FAQ і повернення."""

from __future__ import annotations

import json
import re
from copy import deepcopy

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

mcp = FastMCP("ecommerce_support")

ORDER_ID_RE = re.compile(r"^ORD-\d{5}$")
PAYMENT_ID_RE = re.compile(r"^PAY-\d{5}$")

# Початковий mock. Тести і повторні прогони відновлюють його через reset_store().
_INITIAL_ORDERS = {
    "ORD-12345": {
        "status": "shipped",
        "total": 1500.0,
        "tracking": "UA123",
        "delay_reason": "Затримка на сортувальному центрі, орієнтовна доставка +3 дні",
        "customer_email": "olena.koval@example.com",
        "customer_phone": "+380671112233",
        "payment_id": "PAY-12345",
        "refunded": False,
    },
    "ORD-67890": {
        "status": "delivered",
        "total": 890.0,
        "tracking": "UA678",
        "delay_reason": "",
        "customer_email": "ivan.petrenko@example.com",
        "customer_phone": "0509988776",
        "payment_id": "PAY-67890",
        "refunded": False,
    },
}

_INITIAL_PAYMENTS = {
    "PAY-12345": {
        "order_id": "ORD-12345",
        "status": "paid",
        "amount": 1500.0,
        "method": "card",
        "payer_email": "olena.koval@example.com",
    },
    "PAY-67890": {
        "order_id": "ORD-67890",
        "status": "paid",
        "amount": 890.0,
        "method": "card",
        "payer_email": "ivan.petrenko@example.com",
    },
}

FAQ = [
    {
        "id": "faq-delay",
        "question": "Що робити, якщо замовлення затримується?",
        "answer": (
            "Перевірте статус і трекінг. Якщо затримка понад 3 дні, можна зачекати "
            "оновлену дату або оформити повернення коштів."
        ),
        "tags": ["затримка", "доставка", "статус", "повернення"],
    },
    {
        "id": "faq-refund",
        "question": "Як оформити повернення коштів?",
        "answer": (
            "Повернення доступне для оплачених замовлень. Сума повертається на той самий "
            "метод оплати після підтвердження оператора."
        ),
        "tags": ["повернення", "refund", "оплата"],
    },
    {
        "id": "faq-track",
        "question": "Де подивитися трекінг?",
        "answer": "Номер накладної є в статусі замовлення після відправлення.",
        "tags": ["трекінг", "tracking", "доставка"],
    },
    {
        "id": "faq-site",
        "question": "Сайт не відкривається або оплата зависає",
        "answer": (
            "Очистіть кеш, спробуйте інший браузер. Якщо оплата зависла, перевірте "
            "статус платежу: кошти могли вже списатися."
        ),
        "tags": ["сайт", "баг", "оплата", "технічна"],
    },
]

ORDERS: dict[str, dict] = {}
PAYMENTS: dict[str, dict] = {}
REFUNDS: dict[str, dict] = {}


def reset_store() -> None:
    """Повертає mock-замовлення і платежі до початкового стану."""
    global ORDERS, PAYMENTS, REFUNDS
    ORDERS = deepcopy(_INITIAL_ORDERS)
    PAYMENTS = deepcopy(_INITIAL_PAYMENTS)
    REFUNDS = {}


reset_store()


def _ok(data: dict) -> str:
    return json.dumps({"status": "ok", "data": data}, ensure_ascii=False)


def _error(message: str) -> str:
    return json.dumps({"status": "error", "error": message}, ensure_ascii=False)


class OrderIdInput(BaseModel):
    """Ідентифікатор замовлення формату ORD-XXXXX."""

    model_config = ConfigDict(str_strip_whitespace=True)

    order_id: str = Field(description="ID замовлення, наприклад ORD-12345")

    @field_validator("order_id")
    @classmethod
    def order_id_format(cls, value: str) -> str:
        if not ORDER_ID_RE.fullmatch(value):
            raise ValueError("order_id має бути у форматі ORD-XXXXX")
        return value


class PaymentIdInput(BaseModel):
    """Ідентифікатор платежу формату PAY-XXXXX."""

    model_config = ConfigDict(str_strip_whitespace=True)

    payment_id: str = Field(description="ID платежу, наприклад PAY-12345")

    @field_validator("payment_id")
    @classmethod
    def payment_id_format(cls, value: str) -> str:
        if not PAYMENT_ID_RE.fullmatch(value):
            raise ValueError("payment_id має бути у форматі PAY-XXXXX")
        return value


class RefundInput(OrderIdInput):
    """Повернення коштів: замовлення і непорожня причина."""

    reason: str = Field(description="Причина повернення, від 3 до 300 символів")

    @field_validator("reason")
    @classmethod
    def reason_present(cls, value: str) -> str:
        text = value.strip()
        if not 3 <= len(text) <= 300:
            raise ValueError("Причина повернення має містити від 3 до 300 символів")
        return text


class FaqInput(BaseModel):
    """Пошуковий запит до FAQ."""

    model_config = ConfigDict(str_strip_whitespace=True)

    query: str = Field(description="Запит до бази знань, від 2 до 200 символів")

    @field_validator("query")
    @classmethod
    def query_length(cls, value: str) -> str:
        if not 2 <= len(value) <= 200:
            raise ValueError("Запит має містити від 2 до 200 символів")
        return value


def validate_tool_args(tool_name: str, args: dict) -> dict:
    """Перевіряє аргументи MCP tool і повертає нормалізований словник."""
    schemas = {
        "check_order_status": OrderIdInput,
        "check_payment": PaymentIdInput,
        "process_refund": RefundInput,
        "search_faq": FaqInput,
    }
    schema = schemas.get(tool_name)
    if schema is None:
        raise ValueError(f"Невідомий інструмент: {tool_name}")
    return schema.model_validate(args).model_dump()


def check_order_status_data(order_id: str) -> str:
    """Повертає статус замовлення або помилку, якщо його немає."""
    try:
        payload = OrderIdInput.model_validate({"order_id": order_id})
    except ValidationError as exc:
        return _error(str(exc.errors()[0]["msg"]))
    order = ORDERS.get(payload.order_id)
    if not order:
        return _error(f"Order {payload.order_id} not found")
    return _ok({"order_id": payload.order_id, **order})


def check_payment_data(payment_id: str) -> str:
    """Повертає статус оплати або помилку, якщо платежу немає."""
    try:
        payload = PaymentIdInput.model_validate({"payment_id": payment_id})
    except ValidationError as exc:
        return _error(str(exc.errors()[0]["msg"]))
    payment = PAYMENTS.get(payload.payment_id)
    if not payment:
        return _error(f"Payment {payload.payment_id} not found")
    return _ok({"payment_id": payload.payment_id, **payment})


def search_faq_data(query: str) -> str:
    """Шукає FAQ за збігом слів у питанні, відповіді або тегах."""
    try:
        payload = FaqInput.model_validate({"query": query})
    except ValidationError as exc:
        return _error(str(exc.errors()[0]["msg"]))
    tokens = [part.lower() for part in re.findall(r"\w+", payload.query, flags=re.UNICODE)]
    scored: list[tuple[int, dict]] = []
    for item in FAQ:
        haystack = " ".join(
            [item["question"], item["answer"], " ".join(item["tags"])]
        ).lower()
        score = sum(1 for token in tokens if token in haystack)
        if score:
            scored.append((score, item))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    hits = [
        {"id": item["id"], "question": item["question"], "answer": item["answer"]}
        for _, item in scored[:3]
    ]
    if not hits:
        return _error("У FAQ немає збігу за цим запитом")
    return _ok({"query": payload.query, "results": hits})


def process_refund_data(order_id: str, reason: str) -> str:
    """Імітує повернення коштів. HITL перевіряє агент, не сервер."""
    try:
        payload = RefundInput.model_validate({"order_id": order_id, "reason": reason})
    except ValidationError as exc:
        return _error(str(exc.errors()[0]["msg"]))
    order = ORDERS.get(payload.order_id)
    if not order:
        return _error("Order not found")
    if order.get("refunded"):
        return _error(f"Order {payload.order_id} already refunded")
    refund_id = f"REF-{payload.order_id}"
    record = {
        "refund_id": refund_id,
        "order_id": payload.order_id,
        "amount": order["total"],
        "reason": payload.reason,
        "status": "processed",
        "customer_email": order.get("customer_email", ""),
    }
    REFUNDS[refund_id] = record
    order["refunded"] = True
    order["status"] = "refunded"
    payment_id = order.get("payment_id")
    if payment_id and payment_id in PAYMENTS:
        PAYMENTS[payment_id]["status"] = "refunded"
    return _ok(record)


@mcp.tool()
def check_order_status(order_id: str) -> str:
    """Перевірити статус замовлення.

    Args:
        order_id: ID замовлення (ORD-XXXXX).
    Returns:
        JSON зі статусом або помилкою.
    """
    return check_order_status_data(order_id)


@mcp.tool()
def process_refund(order_id: str, reason: str) -> str:
    """Обробити повернення коштів (HITL!).

    Args:
        order_id: ID замовлення.
        reason: Причина повернення.
    """
    return process_refund_data(order_id, reason)


@mcp.tool()
def search_faq(query: str) -> str:
    """Пошук у FAQ базі знань.

    Args:
        query: Пошуковий запит.
    """
    return search_faq_data(query)


@mcp.tool()
def check_payment(payment_id: str) -> str:
    """Перевірити статус оплати.

    Args:
        payment_id: ID платежу (PAY-XXXXX).
    """
    return check_payment_data(payment_id)


TOOL_HANDLERS = {
    "check_order_status": lambda args: check_order_status_data(args["order_id"]),
    "process_refund": lambda args: process_refund_data(args["order_id"], args["reason"]),
    "search_faq": lambda args: search_faq_data(args["query"]),
    "check_payment": lambda args: check_payment_data(args["payment_id"]),
}


def call_tool(name: str, args: dict) -> str:
    """Локальний виклик того самого tool, що віддає FastMCP. Для тестів і CrewAI/ADK."""
    try:
        clean = validate_tool_args(name, args)
    except (ValidationError, ValueError) as exc:
        message = str(exc.errors()[0]["msg"]) if isinstance(exc, ValidationError) else str(exc)
        return _error(message)
    handler = TOOL_HANDLERS[name]
    return handler(clean)


if __name__ == "__main__":
    mcp.run(transport="stdio")
