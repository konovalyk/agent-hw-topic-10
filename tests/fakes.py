"""Підставна модель для графа без мережі."""

from __future__ import annotations

from langchain_core.messages import AIMessage

from mcp_client import RouteDecision


class ScriptedLLM:
    """Відповіді агента за списком. Structured route задається окремо."""

    def __init__(self, replies: list[AIMessage], route: str = "billing"):
        self.replies = replies
        self.route = route
        self.calls = 0

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        reply = self.replies[min(self.calls, len(self.replies) - 1)]
        self.calls += 1
        return reply

    def with_structured_output(self, schema, **kwargs):
        return _Structured(schema, self.route)


class _Structured:
    def __init__(self, schema, route: str):
        self.schema = schema
        self.route = route

    def invoke(self, messages):
        if self.schema is RouteDecision:
            return RouteDecision(route=self.route, reason="тестовий маршрут")
        return self.schema()


def tool_call(name: str, args: dict, call_id: str) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": call_id, "type": "tool_call"}],
    )
