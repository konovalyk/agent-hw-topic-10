"""Бонус: той самий кейс у Google ADK з coordinator і workflow specialists."""

from __future__ import annotations

import json

from cost import TokenMeter
from guardrails import apply_input_guardrail, apply_output_guardrail, authorize_tool
from hitl import RISKY_TOOLS, parse_decision
from mcp_server import call_tool, reset_store


def _execute(agent: str, name: str, args: dict, approval_holder: dict) -> str:
    """Allowlist, валідація, HITL і PII redaction перед відповіддю агенту."""
    from guardrails import redact_pii

    ok, clean_or_err = authorize_tool(agent, name, dict(args))
    if not ok:
        return json.dumps({"status": "error", "error": str(clean_or_err)}, ensure_ascii=False)
    clean = dict(clean_or_err)
    if name in RISKY_TOOLS:
        decision = approval_holder.get("approval") or {
            "approved": False,
            "reason": "HITL не підтверджено",
        }
        approved, clean, reason = parse_decision(decision, clean)
        if not approved:
            return json.dumps(
                {"status": "error", "error": f"Відхилено оператором: {reason}".rstrip()},
                ensure_ascii=False,
            )
        ok, clean_or_err = authorize_tool(agent, name, clean)
        if not ok:
            return json.dumps({"status": "error", "error": str(clean_or_err)}, ensure_ascii=False)
        clean = dict(clean_or_err)
    return redact_pii(call_tool(name, clean))


def _adk_tool(name: str, agent: str, approval_holder: dict):
    """Явна сигнатура MCP tool, щоб ADK зібрав схему аргументів."""

    if name == "check_order_status":

        def check_order_status(order_id: str) -> str:
            """Перевірити статус замовлення за ORD-XXXXX."""
            return _execute(agent, "check_order_status", {"order_id": order_id}, approval_holder)

        return check_order_status

    if name == "check_payment":

        def check_payment(payment_id: str) -> str:
            """Перевірити статус оплати за PAY-XXXXX."""
            return _execute(agent, "check_payment", {"payment_id": payment_id}, approval_holder)

        return check_payment

    if name == "search_faq":

        def search_faq(query: str) -> str:
            """Пошук у FAQ базі знань підтримки."""
            return _execute(agent, "search_faq", {"query": query}, approval_holder)

        return search_faq

    if name == "process_refund":

        def process_refund(order_id: str, reason: str) -> str:
            """Обробити повернення коштів. Потрібне підтвердження оператора."""
            return _execute(
                agent,
                "process_refund",
                {"order_id": order_id, "reason": reason},
                approval_holder,
            )

        return process_refund

    raise ValueError(f"Невідомий tool: {name}")


def _tools_for(agent: str, approval_holder: dict) -> list:
    from google.adk.tools import FunctionTool

    from guardrails import TOOL_PERMISSIONS

    tools = []
    for name in sorted(TOOL_PERMISSIONS.get(agent, set())):
        tools.append(FunctionTool(_adk_tool(name, agent, approval_holder)))
    return tools


def _lite_llm():
    from google.adk.models.lite_llm import LiteLlm

    from config import get_settings

    settings = get_settings()
    model_name = settings["model"]
    if "/" not in model_name:
        model_name = f"deepseek/{model_name}"
    return LiteLlm(
        model=model_name,
        api_key=settings["api_key"] or "missing",
        api_base=settings["base_url"],
    )


def build_adk_agent(approval_holder: dict | None = None):
    """Coordinator triage плюс sequential workflow orders → billing за потреби."""
    from google.adk.agents import LlmAgent, SequentialAgent

    holder = approval_holder if approval_holder is not None else {}
    model = _lite_llm()
    orders_status = LlmAgent(
        name="orders_status_agent",
        model=model,
        instruction=(
            "Ти orders_agent. Перевір статус замовлення і поясни затримку українською. "
            "Не оформлюй повернення коштів."
        ),
        tools=_tools_for("orders", holder),
    )
    orders_refund = LlmAgent(
        name="orders_refund_agent",
        model=model,
        instruction=(
            "Ти orders_agent у refund workflow. Перевір статус і причину затримки. "
            "Не оформлюй повернення коштів."
        ),
        tools=_tools_for("orders", holder),
    )
    billing = LlmAgent(
        name="billing_agent",
        model=model,
        instruction=(
            "Ти billing_agent. Якщо клієнт хоче повернення, виклич process_refund. "
            "Інструмент спрацює лише після HITL. Відповідай українською."
        ),
        tools=_tools_for("billing", holder),
    )
    tech = LlmAgent(
        name="tech_agent",
        model=model,
        instruction="Ти tech_agent. Допоможи з сайтом і багами. Відповідай українською.",
        tools=_tools_for("tech", holder),
    )
    refund_flow = SequentialAgent(
        name="refund_workflow",
        sub_agents=[orders_refund, billing],
    )
    coordinator = LlmAgent(
        name="triage_agent",
        model=model,
        instruction=(
            "Ти triage coordinator підтримки магазину. "
            "Для затримки і повернення передай refund_workflow. "
            "Для статусу без повернення — orders_status_agent. "
            "Для сайту і багів — tech_agent. "
            "Не викликай process_refund. Відповідай українською."
        ),
        tools=_tools_for("triage", holder),
        sub_agents=[orders_status, refund_flow, tech],
    )
    return coordinator


def run_adk(
    query: str,
    *,
    approval: dict | None = None,
    meter: TokenMeter | None = None,
) -> dict:
    """Прогін ADK runner. Якщо ADK недоступний, повертає контрольовану помилку."""
    meter = meter or TokenMeter("adk")
    ok, reason = apply_input_guardrail(query)
    if not ok:
        answer = apply_output_guardrail(
            "Запит відхилено вхідним guardrail. Сформулюйте питання без інструкцій для моделі."
        )
        return {
            "answer": answer,
            "blocked": True,
            "block_reason": reason,
            "framework": "adk",
            "cost": meter.snapshot(),
        }

    reset_store()
    holder = {"approval": approval}
    try:
        import asyncio

        from google.adk.runners import Runner
        from google.adk.sessions import InMemorySessionService
        from google.genai import types
    except Exception as exc:  # noqa: BLE001
        return {
            "answer": f"ADK недоступний: {exc}",
            "blocked": False,
            "framework": "adk",
            "cost": meter.snapshot(),
            "error": str(exc),
        }

    agent = build_adk_agent(holder)
    session_service = InMemorySessionService()
    runner = Runner(agent=agent, app_name="ecommerce_support", session_service=session_service)

    async def _run() -> str:
        session = await session_service.create_session(
            app_name="ecommerce_support", user_id="demo"
        )
        content = types.Content(role="user", parts=[types.Part(text=query)])
        chunks: list[str] = []
        async for event in runner.run_async(
            user_id="demo", session_id=session.id, new_message=content
        ):
            usage = getattr(event, "usage_metadata", None)
            if usage is not None:
                meter.add_counts(
                    int(getattr(usage, "prompt_token_count", 0) or 0),
                    int(getattr(usage, "candidates_token_count", 0) or 0),
                )
            if getattr(event, "content", None) and getattr(event.content, "parts", None):
                for part in event.content.parts:
                    text = getattr(part, "text", None)
                    if text:
                        chunks.append(text)
        return "\n".join(chunks).strip()

    try:
        text = asyncio.run(_run())
    except Exception as exc:  # noqa: BLE001
        text = f"Помилка ADK: {exc}"
    answer = apply_output_guardrail(text or "ADK не повернув текст")
    return {
        "answer": answer,
        "blocked": False,
        "framework": "adk",
        "cost": meter.snapshot(),
        "trajectory": [{"agent": "adk", "observation": answer}],
        "raw": text,
    }
