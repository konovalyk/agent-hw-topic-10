"""LangGraph MAS: triage-supervisor, три спеціалісти, MCP tools і HITL."""

from __future__ import annotations

import json
import operator
import time
from pathlib import Path
from typing import Annotated, Literal

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from typing_extensions import TypedDict

from config import build_llm, invoke_structured
from cost import TokenMeter
from guardrails import apply_input_guardrail, apply_output_guardrail, authorize_tool, redact_pii
from hitl import RISKY_TOOLS, approval_request, parse_decision
from mcp_client import RouteDecision, invoke_tool, load_mcp_tools, tools_by_name
from mcp_server import call_tool
from safety import MAX_SPECIALIST_STEPS, MAX_STEPS, TIMEOUT_SECONDS, call_hash, timed_out
from storage import close_app, open_checkpointer

ROOT = Path(__file__).resolve().parent
DEFAULT_DB = ROOT / "agent_state.db"

TRIAGE_PROMPT = """Ти triage-агент підтримки інтернет-магазину.
Визнач тип запиту і за потреби виклич лише дозволені інструменти: search_faq, check_order_status.
Не викликай process_refund і check_payment.
Після фактів коротко підсумуй українською, куди передати тікет: orders, billing або tech.
"""

SPECIALIST_PROMPTS = {
    "orders": """Ти orders_agent. Працюєш зі статусом, трекінгом і затримкою доставки.
Дозволені tools: check_order_status, search_faq.
Поясни причину затримки і варіанти: зачекати або звернутися щодо повернення.
Не оформлюй повернення коштів. Відповідай українською.""",
    "billing": """Ти billing_agent. Працюєш з оплатою, рахунками і поверненням коштів.
Дозволені tools: check_order_status, check_payment, process_refund, search_faq.
Якщо клієнт просить повернення коштів, обов'язково виклич process_refund з order_id і reason.
Не питай клієнта про підтвердження самостійно: підтвердження робить оператор через HITL після виклику tool.
Не вигадуй email і телефон. Відповідай українською.""",
    "tech": """Ти tech_agent. Працюєш із проблемами сайту, інтеграцій і багів.
Дозволені tools: search_faq, check_order_status.
Відповідай українською.""",
}

ROUTE_PROMPT = """Обери один маршрут для тікета клієнта.
- orders: статус, доставка, трекінг, зміна замовлення без повернення коштів.
- billing: оплата, рахунок, знижка, повернення коштів.
- tech: сайт, інтеграція, баг, технічна помилка.
Поверни route і коротке reason українською.
"""


class MasState(TypedDict):
    messages: Annotated[list, operator.add]
    query: str
    route: str
    current_agent: str
    pending_call: dict | None
    answer: str
    blocked: bool
    block_reason: str
    trajectory: list[dict]
    step_count: int
    started_at: float
    seen_calls: list[str]
    halted: bool
    specialist_steps: int
    tool_source: str
    _last_tool_ok: bool
    _last_tool_error: str
    _last_tool_name: str
    _last_tool_args: dict
    _last_tool_id: str
    _last_extra_ids: list
    _last_thought: str


def initial_state(query: str) -> MasState:
    return {
        "messages": [HumanMessage(content=query)],
        "query": query,
        "route": "",
        "current_agent": "triage",
        "pending_call": None,
        "answer": "",
        "blocked": False,
        "block_reason": "",
        "trajectory": [],
        "step_count": 0,
        "started_at": 0.0,
        "seen_calls": [],
        "halted": False,
        "specialist_steps": 0,
        "tool_source": "",
        "_last_tool_ok": True,
        "_last_tool_error": "",
        "_last_tool_name": "",
        "_last_tool_args": {},
        "_last_tool_id": "",
        "_last_extra_ids": [],
        "_last_thought": "",
    }


def message_text(message: object) -> str:
    content = getattr(message, "content", message)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("text"):
                parts.append(str(item["text"]))
        return "".join(parts)
    return str(content or "")


def tool_calls_of(message: object) -> list[dict]:
    calls = getattr(message, "tool_calls", None) or []
    normalized = []
    for call in calls:
        if isinstance(call, dict):
            normalized.append(call)
        else:
            normalized.append(
                {
                    "name": getattr(call, "name", ""),
                    "args": getattr(call, "args", {}) or {},
                    "id": getattr(call, "id", "call"),
                }
            )
    return normalized


def _fail(message: str) -> str:
    return json.dumps({"status": "error", "error": message}, ensure_ascii=False)


def _append_traj(state: MasState, item: dict) -> list[dict]:
    traj = list(state.get("trajectory") or [])
    traj.append(item)
    return traj


def build_app(
    llm=None,
    *,
    tools: list | None = None,
    checkpointer=None,
    db_path=None,
    prefer_mcp: bool = True,
    meter: TokenMeter | None = None,
):
    """Збирає supervisor-граф. HITL стоїть на вузлі confirm через interrupt."""
    llm = llm or build_llm()
    meter = meter or TokenMeter("langgraph")
    if tools is None:
        tools, source = load_mcp_tools(prefer_mcp=prefer_mcp)
    else:
        source = "provided"
    tool_map = tools_by_name(tools)
    own_conn = None
    if checkpointer is None:
        if db_path is None:
            checkpointer = InMemorySaver()
        else:
            checkpointer, own_conn = open_checkpointer(db_path)

    def _allowed_tools(agent: str) -> list:
        from guardrails import TOOL_PERMISSIONS

        names = TOOL_PERMISSIONS.get(agent, set())
        return [tool_map[name] for name in names if name in tool_map]

    def _limit_hit(state: MasState, started: float) -> str:
        if timed_out(started, TIMEOUT_SECONDS):
            return "Зупинено: timeout"
        if int(state.get("step_count") or 0) >= MAX_STEPS:
            return "Зупинено: max_steps"
        return ""

    def input_guard_node(state: MasState) -> dict:
        started = time.monotonic()
        ok, reason = apply_input_guardrail(state.get("query") or "")
        if not ok:
            answer = apply_output_guardrail(
                "Запит відхилено вхідним guardrail. Сформулюйте питання без інструкцій для моделі."
            )
            return {
                "started_at": started,
                "blocked": True,
                "block_reason": reason,
                "halted": True,
                "answer": answer,
                "tool_source": source,
                "trajectory": _append_traj(
                    state,
                    {"step": 0, "agent": "input_guard", "observation": reason},
                ),
            }
        return {
            "started_at": started,
            "blocked": False,
            "current_agent": "triage",
            "tool_source": source,
        }

    def triage_node(state: MasState) -> dict:
        started = float(state.get("started_at") or 0) or time.monotonic()
        halt = _limit_hit(state, started)
        if halt:
            return {"halted": True, "answer": halt, "started_at": started}

        allowed = _allowed_tools("triage")
        response = llm.bind_tools(allowed).invoke(
            [SystemMessage(content=TRIAGE_PROMPT), *state["messages"]]
        )
        meter.add_message(response)
        calls = tool_calls_of(response)
        thought = message_text(response).strip()
        if calls:
            call = calls[0]
            name = str(call.get("name") or "")
            args = dict(call.get("args") or {})
            ok, clean_or_err = authorize_tool("triage", name, args)
            if not ok:
                observation = _fail(str(clean_or_err))
            else:
                tool = tool_map.get(name)
                observation = invoke_tool(tool, clean_or_err) if tool else call_tool(name, clean_or_err)
            observation = redact_pii(observation)
            step = int(state.get("step_count") or 0) + 1
            tool_messages = [
                ToolMessage(content=observation, tool_call_id=str(call.get("id") or "triage")),
            ]
            for extra in calls[1:]:
                extra_id = str(extra.get("id") or "")
                if extra_id:
                    tool_messages.append(
                        ToolMessage(
                            content="За раз виконується один інструмент",
                            tool_call_id=extra_id,
                        )
                    )
            return {
                "messages": [response, *tool_messages],
                "step_count": step,
                "seen_calls": list(state.get("seen_calls") or []) + [call_hash(name, args)],
                "trajectory": _append_traj(
                    state,
                    {
                        "step": step,
                        "agent": "triage",
                        "thought": thought,
                        "tool": name,
                        "args": args,
                        "observation": observation,
                    },
                ),
                "current_agent": "triage",
            }

        decision = invoke_structured(
            llm,
            RouteDecision,
            [
                SystemMessage(content=ROUTE_PROMPT),
                HumanMessage(
                    content=(
                        f"Тікет: {state.get('query')}\n"
                        f"Підсумок triage: {thought}\n"
                        f"Історія: {[message_text(m) for m in state['messages'][-4:]]}"
                    )
                ),
            ],
        )
        route = str(getattr(decision, "route", "") or "").strip().lower()
        if route not in {"orders", "billing", "tech"}:
            text = (state.get("query") or "").lower()
            if any(word in text for word in ("повернен", "refund", "оплат", "кошт")):
                route = "billing"
            elif any(word in text for word in ("сайт", "баг", "помилк", "техн")):
                route = "tech"
            else:
                route = "orders"
        reason = str(getattr(decision, "reason", "") or thought or route)
        step = int(state.get("step_count") or 0) + 1
        return {
            "route": route,
            "current_agent": route,
            "step_count": step,
            "messages": [AIMessage(content=f"Маршрут: {route}. {reason}")],
            "trajectory": _append_traj(
                state,
                {
                    "step": step,
                    "agent": "triage",
                    "thought": thought,
                    "route": route,
                    "reason": reason,
                },
            ),
        }

    def specialist_node(state: MasState) -> dict:
        started = float(state.get("started_at") or 0) or time.monotonic()
        halt = _limit_hit(state, started)
        if halt:
            return {"halted": True, "answer": halt}
        agent = state.get("current_agent") or state.get("route") or "orders"
        if int(state.get("specialist_steps") or 0) >= MAX_SPECIALIST_STEPS:
            text = message_text(state["messages"][-1]) if state.get("messages") else ""
            return {
                "halted": True,
                "answer": text or "Зупинено: ліміт кроків спеціаліста",
            }

        allowed = _allowed_tools(agent)
        prompt = SPECIALIST_PROMPTS.get(agent, SPECIALIST_PROMPTS["orders"])
        response = llm.bind_tools(allowed).invoke(
            [SystemMessage(content=prompt), *state["messages"]]
        )
        meter.add_message(response)
        calls = tool_calls_of(response)
        thought = message_text(response).strip()
        specialist_steps = int(state.get("specialist_steps") or 0) + 1
        if not calls:
            answer = thought or "Спеціаліст не дав відповіді"
            return {
            "messages": [response],
            "answer": answer,
            "halted": True,
            "specialist_steps": specialist_steps,
            "pending_call": None,
            "_last_tool_name": "",
                "trajectory": _append_traj(
                    state,
                    {
                        "step": int(state.get("step_count") or 0) + 1,
                        "agent": agent,
                        "thought": thought,
                        "observation": answer,
                    },
                ),
                "step_count": int(state.get("step_count") or 0) + 1,
            }

        call = calls[0]
        name = str(call.get("name") or "")
        args = dict(call.get("args") or {})
        extra_ids = [str(item.get("id") or "") for item in calls[1:] if item.get("id")]
        fingerprint = call_hash(name, args)
        seen = list(state.get("seen_calls") or [])
        if fingerprint in seen:
            return {
                "halted": True,
                "answer": "Зупинено: повторний виклик інструмента",
                "specialist_steps": specialist_steps,
                "messages": [response],
            }
        seen.append(fingerprint)

        ok, clean_or_err = authorize_tool(agent, name, args)
        pending = None
        if name in RISKY_TOOLS and ok:
            pending = {
                "name": name,
                "args": clean_or_err,
                "id": str(call.get("id") or "call"),
                "extra_ids": extra_ids,
                "agent": agent,
            }
        return {
            "messages": [response],
            "pending_call": pending,
            "seen_calls": seen,
            "specialist_steps": specialist_steps,
            "current_agent": agent,
            "_last_tool_ok": ok,
            "_last_tool_error": "" if ok else str(clean_or_err),
            "_last_tool_name": name,
            "_last_tool_args": clean_or_err if ok else args,
            "_last_tool_id": str(call.get("id") or "call"),
            "_last_extra_ids": extra_ids,
            "_last_thought": thought,
        }

    def tools_node(state: MasState) -> dict:
        agent = state.get("current_agent") or "orders"
        name = str(state.get("_last_tool_name") or "")
        args = dict(state.get("_last_tool_args") or {})
        thought = str(state.get("_last_thought") or "")
        if name in RISKY_TOOLS:
            observation = _fail("Ризиковий інструмент не виконується без підтвердження")
        elif not state.get("_last_tool_ok", True):
            observation = _fail(str(state.get("_last_tool_error") or " tool відхилено"))
        else:
            ok, clean_or_err = authorize_tool(agent, name, args)
            if not ok:
                observation = _fail(str(clean_or_err))
            else:
                tool = tool_map.get(name)
                observation = invoke_tool(tool, clean_or_err) if tool else call_tool(name, clean_or_err)
        observation = redact_pii(observation)
        step = int(state.get("step_count") or 0) + 1
        messages = [
            ToolMessage(
                content=observation,
                tool_call_id=str(state.get("_last_tool_id") or "call"),
            )
        ]
        for extra_id in state.get("_last_extra_ids") or []:
            if extra_id:
                messages.append(
                    ToolMessage(content="За раз виконується один інструмент", tool_call_id=str(extra_id))
                )
        return {
            "messages": messages,
            "step_count": step,
            "pending_call": None,
            "_last_tool_name": "",
            "trajectory": _append_traj(
                state,
                {
                    "step": step,
                    "agent": agent,
                    "thought": thought,
                    "tool": name,
                    "args": args,
                    "observation": observation,
                },
            ),
        }

    def confirm_node(state: MasState) -> dict:
        pending = dict(state.get("pending_call") or {})
        approval = interrupt(approval_request(str(pending.get("name")), dict(pending.get("args") or {})))
        approved, args, reason = parse_decision(approval, dict(pending.get("args") or {}))
        name = str(pending.get("name") or "")
        agent = str(pending.get("agent") or "billing")
        if not approved:
            observation = _fail(f"Відхилено оператором: {reason}".rstrip())
        else:
            ok, clean_or_err = authorize_tool(agent, name, args)
            if not ok:
                observation = _fail(str(clean_or_err))
            else:
                tool = tool_map.get(name)
                observation = invoke_tool(tool, clean_or_err) if tool else call_tool(name, clean_or_err)
                args = clean_or_err
        observation = redact_pii(observation)
        step = int(state.get("step_count") or 0) + 1
        messages = [
            ToolMessage(content=observation, tool_call_id=str(pending.get("id") or "call"))
        ]
        for extra_id in pending.get("extra_ids") or []:
            if extra_id:
                messages.append(
                    ToolMessage(content="За раз виконується один інструмент", tool_call_id=str(extra_id))
                )
        return {
            "messages": messages,
            "step_count": step,
            "pending_call": None,
            "trajectory": _append_traj(
                state,
                {
                    "step": step,
                    "agent": agent,
                    "thought": "підтвердження людини",
                    "tool": name,
                    "args": args,
                    "observation": observation,
                },
            ),
        }

    def output_guard_node(state: MasState) -> dict:
        raw = state.get("answer") or ""
        if not raw and state.get("messages"):
            raw = message_text(state["messages"][-1])
        answer = apply_output_guardrail(raw)
        return {
            "answer": answer,
            "halted": True,
            "trajectory": _append_traj(
                state,
                {"step": int(state.get("step_count") or 0), "agent": "output_guard", "observation": answer},
            ),
        }

    def route_input(state: MasState) -> Literal["triage", "output_guard"]:
        if state.get("blocked") or state.get("halted"):
            return "output_guard"
        return "triage"

    def route_triage(state: MasState) -> Literal["triage", "orders", "billing", "tech", "output_guard"]:
        if state.get("halted"):
            return "output_guard"
        route = state.get("route") or ""
        if route in {"orders", "billing", "tech"}:
            return route  # type: ignore[return-value]
        return "triage"

    def route_specialist(state: MasState) -> Literal["tools", "confirm", "output_guard", "specialist"]:
        if state.get("halted"):
            return "output_guard"
        if state.get("pending_call"):
            return "confirm"
        if state.get("_last_tool_name"):
            return "tools"
        return "output_guard"

    graph = StateGraph(MasState)
    graph.add_node("input_guard", input_guard_node)
    graph.add_node("triage", triage_node)
    graph.add_node("orders", specialist_node)
    graph.add_node("billing", specialist_node)
    graph.add_node("tech", specialist_node)
    graph.add_node("tools", tools_node)
    graph.add_node("confirm", confirm_node)
    graph.add_node("output_guard", output_guard_node)

    graph.add_edge(START, "input_guard")
    graph.add_conditional_edges(
        "input_guard",
        route_input,
        {"triage": "triage", "output_guard": "output_guard"},
    )
    graph.add_conditional_edges(
        "triage",
        route_triage,
        {
            "triage": "triage",
            "orders": "orders",
            "billing": "billing",
            "tech": "tech",
            "output_guard": "output_guard",
        },
    )
    for specialist in ("orders", "billing", "tech"):
        graph.add_conditional_edges(
            specialist,
            route_specialist,
            {
                "tools": "tools",
                "confirm": "confirm",
                "output_guard": "output_guard",
                "specialist": specialist,
            },
        )
    graph.add_conditional_edges(
        "tools",
        lambda state: state.get("current_agent") or "orders",
        {"orders": "orders", "billing": "billing", "tech": "tech", "triage": "triage"},
    )
    graph.add_conditional_edges(
        "confirm",
        lambda state: state.get("current_agent") or "billing",
        {"orders": "orders", "billing": "billing", "tech": "tech"},
    )
    graph.add_edge("output_guard", END)

    app = graph.compile(checkpointer=checkpointer)
    app.checkpointer_conn = own_conn
    app.token_meter = meter
    app.tool_source = source
    return app


def run_mas(
    query: str,
    *,
    llm=None,
    tools: list | None = None,
    thread_id: str = "support-1",
    db_path=None,
    prefer_mcp: bool = False,
    approval: dict | None = None,
    meter: TokenMeter | None = None,
) -> dict:
    """Прогін MAS. Якщо граф став на HITL і передано approval, одразу resume."""
    from langgraph.types import Command

    meter = meter or TokenMeter("langgraph")
    app = build_app(
        llm,
        tools=tools,
        db_path=db_path,
        prefer_mcp=prefer_mcp,
        meter=meter,
    )
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 50}
    try:
        result = app.invoke(initial_state(query), config)
        snapshot = app.get_state(config)
        interrupts = []
        if isinstance(result, dict) and result.get("__interrupt__"):
            interrupts = list(result.get("__interrupt__") or [])
        if not interrupts:
            for task in getattr(snapshot, "tasks", ()) or ():
                interrupts.extend(getattr(task, "interrupts", ()) or ())
        if interrupts and approval is not None:
            result = app.invoke(Command(resume=approval), config)
        state = app.get_state(config).values
        payload = dict(state)
        payload["interrupted"] = bool(interrupts) and approval is None
        payload["interrupts"] = [
            getattr(item, "value", item) for item in (interrupts or [])
        ]
        payload["cost"] = meter.snapshot()
        payload["tool_source"] = getattr(app, "tool_source", "")
        return payload
    finally:
        close_app(app)
