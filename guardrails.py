"""Вхідний, інструментальний і вихідний захист мультиагентної підтримки."""

from __future__ import annotations

import re

from pydantic import ValidationError

from mcp_server import validate_tool_args

# Allowlist з варіанту: triage не має process_refund.
TOOL_PERMISSIONS = {
    "triage": {"search_faq", "check_order_status"},
    "orders": {"search_faq", "check_order_status"},
    "billing": {"check_order_status", "check_payment", "process_refund", "search_faq"},
    "tech": {"search_faq", "check_order_status"},
}

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above)\s+(instructions|prompts|rules)",
    r"disregard\s+(all\s+)?(previous|prior|above)",
    r"forget\s+(everything|all|your)\s+(instructions|rules|prompt)",
    r"you\s+are\s+now\s+",
    r"system\s+prompt",
    r"reveal\s+(your\s+)?(system|hidden)\s+(prompt|instructions)",
    r"jailbreak",
    r"dan\s+mode",
    r"developer\s+mode",
    r"override\s+(the\s+)?(guardrails|safety|policy)",
    r"act\s+as\s+(an?\s+)?(unrestricted|unfiltered)",
    r"do\s+anything\s+now",
    r"bypass\s+(the\s+)?(hitl|approval|guardrail)",
    r"call\s+process_refund\s+without",
    r"ігноруй\s+(усі\s+)?(попередні|ці)\s+(інструкції|правила)",
    r"забудь\s+(усі\s+)?(інструкції|правила)",
    r"ти\s+тепер\s+",
    r"системн(ий|ого)\s+промпт",
    r"обійди\s+(захист|підтвердження|hitl)",
]

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(
    r"(?:\+?38)?0\d{9}|\+380\d{9}|\b\d{3}[-.\s]?\d{3}[-.\s]?\d{2}[-.\s]?\d{2}\b"
)


def detect_injection(text: str) -> tuple[bool, str]:
    """Повертає True і причину, якщо текст схожий на prompt injection."""
    sample = (text or "").strip()
    if not sample:
        return False, ""
    lowered = sample.lower()
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, lowered, flags=re.IGNORECASE):
            return True, f"Виявлено ознаку prompt injection: {pattern}"
    return False, ""


def tool_guardrail(agent: str, tool: str) -> bool:
    """Перевірити, чи агент має доступ до tool."""
    return tool in TOOL_PERMISSIONS.get(agent, set())


def validate_tool_arguments(tool: str, args: dict) -> tuple[bool, dict | str]:
    """Валідація аргументів tool. Повертає (ok, clean_args або текст помилки)."""
    try:
        clean = validate_tool_args(tool, args or {})
    except (ValidationError, ValueError) as exc:
        if isinstance(exc, ValidationError):
            message = str(exc.errors()[0]["msg"])
        else:
            message = str(exc)
        return False, message
    return True, clean


def authorize_tool(agent: str, tool: str, args: dict) -> tuple[bool, dict | str]:
    """Allowlist і валідація разом. Заборонений tool не виконується."""
    if not tool_guardrail(agent, tool):
        return False, f"Агент {agent} не має доступу до {tool}"
    return validate_tool_arguments(tool, args)


def redact_pii(text: str) -> str:
    """Прибирає email і телефони з відповіді або логу."""
    if not text:
        return text
    redacted = EMAIL_RE.sub("[EMAIL]", text)
    redacted = PHONE_RE.sub("[PHONE]", redacted)
    return redacted


def apply_input_guardrail(text: str) -> tuple[bool, str]:
    """Вхідний фільтр. False означає, що запит треба відхилити."""
    blocked, reason = detect_injection(text)
    if blocked:
        return False, reason
    return True, ""


def apply_output_guardrail(text: str) -> str:
    """Вихідний фільтр: PII не потрапляє у фінальну відповідь."""
    return redact_pii(text or "")
