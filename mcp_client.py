"""Завантаження MCP tools через langchain-mcp-adapters і локальний запасний шлях."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from mcp_server import (
    FaqInput,
    OrderIdInput,
    PaymentIdInput,
    RefundInput,
    call_tool,
)

ROOT = Path(__file__).resolve().parent
MCP_SERVER = ROOT / "mcp_server.py"


class CheckOrderStatusInput(OrderIdInput):
    pass


class CheckPaymentInput(PaymentIdInput):
    pass


class ProcessRefundInput(RefundInput):
    pass


class SearchFaqInput(FaqInput):
    pass


def _run_local(name: str, **kwargs) -> str:
    return call_tool(name, kwargs)


def local_langchain_tools() -> list[StructuredTool]:
    """Ті самі 4 tools, що на FastMCP. Для тестів і коли stdio-клієнт недоступний."""

    def check_order_status(order_id: str) -> str:
        """Перевірити статус замовлення."""
        return _run_local("check_order_status", order_id=order_id)

    def process_refund(order_id: str, reason: str) -> str:
        """Обробити повернення коштів."""
        return _run_local("process_refund", order_id=order_id, reason=reason)

    def search_faq(query: str) -> str:
        """Пошук у FAQ."""
        return _run_local("search_faq", query=query)

    def check_payment(payment_id: str) -> str:
        """Перевірити статус оплати."""
        return _run_local("check_payment", payment_id=payment_id)

    return [
        StructuredTool.from_function(
            func=check_order_status,
            name="check_order_status",
            description="Перевірити статус замовлення за ORD-XXXXX.",
            args_schema=CheckOrderStatusInput,
        ),
        StructuredTool.from_function(
            func=process_refund,
            name="process_refund",
            description="Обробити повернення коштів. Ризикова дія, потрібен HITL.",
            args_schema=ProcessRefundInput,
        ),
        StructuredTool.from_function(
            func=search_faq,
            name="search_faq",
            description="Пошук у FAQ базі знань підтримки.",
            args_schema=SearchFaqInput,
        ),
        StructuredTool.from_function(
            func=check_payment,
            name="check_payment",
            description="Перевірити статус оплати за PAY-XXXXX.",
            args_schema=CheckPaymentInput,
        ),
    ]


def _stdio_params() -> dict:
    return {
        "support": {
            "command": sys.executable,
            "args": [str(MCP_SERVER)],
            "transport": "stdio",
        }
    }


async def _load_mcp_tools_async() -> list:
    from langchain_mcp_adapters.client import MultiServerMCPClient

    client = MultiServerMCPClient(_stdio_params())
    tools = await client.get_tools()
    return list(tools)


def load_mcp_tools(*, prefer_mcp: bool = True) -> tuple[list, str]:
    """Повертає tools і джерело: mcp або local.

    Живий агент підключає FastMCP через langchain-mcp-adapters.
    Якщо stdio-сесія не піднялась, лишаються локальні обгортки тих самих функцій.
    """
    if prefer_mcp:
        try:
            tools = asyncio.run(_load_mcp_tools_async())
            if tools:
                return tools, "mcp"
        except Exception:
            pass
    return local_langchain_tools(), "local"


def _unwrap_tool_result(result: object) -> str:
    """Дістає текст із відповіді MCP adapter або звичайного tool."""
    if result is None:
        return ""
    if isinstance(result, str):
        text = result.strip()
        if text.startswith("[") and '"type"' in text and '"text"' in text:
            try:
                loaded = json.loads(text)
            except json.JSONDecodeError:
                return result
            return _unwrap_tool_result(loaded)
        return result
    if isinstance(result, dict):
        if "text" in result:
            return str(result["text"])
        return json.dumps(result, ensure_ascii=False)
    if isinstance(result, list):
        parts = [_unwrap_tool_result(item) for item in result]
        return "\n".join(part for part in parts if part)
    content = getattr(result, "content", None)
    if content is not None:
        return _unwrap_tool_result(content)
    return str(result)


def invoke_tool(tool, args: dict) -> str:
    """Синхронний виклик LangChain/MCP tool. MCP tools часто асинхронні."""
    try:
        result = tool.invoke(args)
    except NotImplementedError:
        result = asyncio.run(tool.ainvoke(args))
    except Exception:
        if hasattr(tool, "ainvoke"):
            result = asyncio.run(tool.ainvoke(args))
        else:
            raise
    if hasattr(result, "__await__"):
        result = asyncio.run(result)
    return _unwrap_tool_result(result)


def tools_by_name(tools: list) -> dict:
    return {getattr(item, "name", ""): item for item in tools}


class RouteDecision(BaseModel):
    """Рішення triage: куди передати тікет."""

    route: str = Field(description="orders, billing або tech")
    reason: str = Field(description="Коротке пояснення маршруту")
