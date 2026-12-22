"""Той самий кейс підтримки в CrewAI: manager/triage і три спеціалісти."""

from __future__ import annotations

import json
from cost import TokenMeter
from guardrails import apply_input_guardrail, apply_output_guardrail, authorize_tool
from hitl import RISKY_TOOLS, parse_decision
from mcp_server import call_tool, reset_store

CREW_ROLES = {
    "triage": {
        "role": "Triage coordinator",
        "goal": "Класифікувати тікет і передати orders, billing або tech",
        "backstory": "Маршрутизатор підтримки. Не оформлює повернення коштів.",
    },
    "orders": {
        "role": "Orders specialist",
        "goal": "Пояснити статус, трекінг і затримку замовлення",
        "backstory": "Знає логістику магазину і FAQ доставки.",
    },
    "billing": {
        "role": "Billing specialist",
        "goal": "Перевірити оплату і підготувати повернення коштів",
        "backstory": "Працює з платежами. Повернення лише після підтвердження людини.",
    },
    "tech": {
        "role": "Technical specialist",
        "goal": "Допомогти з сайтом, інтеграціями і багами",
        "backstory": "Технічна підтримка вітрини магазину.",
    },
}


def _execute(agent: str, name: str, args: dict, approval: dict | None) -> str:
    """Allowlist, валідація і HITL перед викликом MCP-функції."""
    ok, clean_or_err = authorize_tool(agent, name, dict(args))
    if not ok:
        return json.dumps({"status": "error", "error": str(clean_or_err)}, ensure_ascii=False)
    clean = dict(clean_or_err)
    if name in RISKY_TOOLS:
        decision = approval if approval is not None else {"approved": False, "reason": "HITL не підтверджено"}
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
    from guardrails import redact_pii

    return redact_pii(call_tool(name, clean))


def _crew_tool(name: str, agent: str, approval: dict | None):
    """Обгортка MCP tool з явною сигнатурою, бо CrewAI вимагає docstring."""
    from crewai.tools import tool

    if name == "check_order_status":

        @tool("check_order_status")
        def check_order_status(order_id: str) -> str:
            """Перевірити статус замовлення за ORD-XXXXX."""
            return _execute(agent, "check_order_status", {"order_id": order_id}, approval)

        return check_order_status

    if name == "check_payment":

        @tool("check_payment")
        def check_payment(payment_id: str) -> str:
            """Перевірити статус оплати за PAY-XXXXX."""
            return _execute(agent, "check_payment", {"payment_id": payment_id}, approval)

        return check_payment

    if name == "search_faq":

        @tool("search_faq")
        def search_faq(query: str) -> str:
            """Пошук у FAQ базі знань підтримки."""
            return _execute(agent, "search_faq", {"query": query}, approval)

        return search_faq

    if name == "process_refund":

        @tool("process_refund")
        def process_refund(order_id: str, reason: str) -> str:
            """Обробити повернення коштів. Потрібне підтвердження оператора."""
            return _execute(
                agent,
                "process_refund",
                {"order_id": order_id, "reason": reason},
                approval,
            )

        return process_refund

    raise ValueError(f"Невідомий tool: {name}")


def _tools_for(agent: str, approval: dict | None) -> list:
    from guardrails import TOOL_PERMISSIONS

    return [_crew_tool(name, agent, approval) for name in sorted(TOOL_PERMISSIONS.get(agent, set()))]


def _build_llm():
    from crewai import LLM

    from config import get_settings

    settings = get_settings()
    return LLM(
        model=settings["model"],
        api_key=settings["api_key"] or "missing",
        base_url=settings["base_url"],
        temperature=0,
    )


def run_crewai(
    query: str,
    *,
    approval: dict | None = None,
    meter: TokenMeter | None = None,
) -> dict:
    """Ієрархічний Crew: triage координує specialists. Повертає відповідь і метрики."""
    meter = meter or TokenMeter("crewai")
    ok, reason = apply_input_guardrail(query)
    if not ok:
        answer = apply_output_guardrail(
            "Запит відхилено вхідним guardrail. Сформулюйте питання без інструкцій для моделі."
        )
        return {
            "answer": answer,
            "blocked": True,
            "block_reason": reason,
            "framework": "crewai",
            "cost": meter.snapshot(),
            "trajectory": [{"agent": "input_guard", "observation": reason}],
        }

    import os

    os.environ.setdefault("CREWAI_TRACING_ENABLED", "false")
    os.environ.setdefault("OTEL_SDK_DISABLED", "true")
    from crewai import Agent, Crew, Process, Task

    reset_store()
    llm = _build_llm()
    agents = {}
    for key, meta in CREW_ROLES.items():
        agents[key] = Agent(
            role=meta["role"],
            goal=meta["goal"],
            backstory=meta["backstory"],
            llm=llm,
            tools=_tools_for(key, approval if key == "billing" else None),
            allow_delegation=key == "triage",
            verbose=False,
        )

    triage_task = Task(
        description=(
            "Опрацюй тікет клієнта і передай роботу потрібному спеціалісту.\n"
            f"Тікет: {query}\n"
            "Якщо клієнт просить повернення коштів, делегуй billing. "
            "Не викликай process_refund самостійно."
        ),
        expected_output="Короткий підсумок українською: тип запиту і кому передати тікет.",
        agent=agents["triage"],
    )
    billing_task = Task(
        description=(
            "Заверши billing-частину того самого тікета.\n"
            f"Тікет: {query}\n"
            "Перевір оплату і, якщо клієнт просить повернення, виклич process_refund "
            "з order_id і reason. Не питай клієнта про підтвердження: HITL уже стоїть на tool."
        ),
        expected_output="Короткий підсумок українською: статус, причина, чи виконано повернення.",
        agent=agents["billing"],
        context=[triage_task],
    )
    crew = Crew(
        agents=[agents["triage"], agents["orders"], agents["billing"], agents["tech"]],
        tasks=[triage_task, billing_task],
        process=Process.hierarchical,
        manager_llm=llm,
        verbose=False,
    )
    raw = crew.kickoff()
    text = str(raw)
    usage = getattr(crew, "usage_metrics", None)
    if usage is not None:
        meter.add_counts(
            int(getattr(usage, "prompt_tokens", 0) or 0),
            int(getattr(usage, "completion_tokens", 0) or 0),
        )
    answer = apply_output_guardrail(text)
    return {
        "answer": answer,
        "blocked": False,
        "framework": "crewai",
        "cost": meter.snapshot(),
        "trajectory": [{"agent": "crew", "observation": answer}],
        "raw": text,
    }
