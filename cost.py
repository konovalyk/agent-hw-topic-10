"""Підрахунок токенів і орієнтовної вартості прогону."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COST_PATH = ROOT / "cost_report.json"

# Орієнтир DeepSeek: вхід дешевший за вихід. Це порівняльна оцінка, не рахунок.
INPUT_USD_PER_1M = 0.14
OUTPUT_USD_PER_1M = 0.28


class TokenMeter:
    """Накопичує usage_metadata з відповідей моделі."""

    def __init__(self, framework: str):
        self.framework = framework
        self.input_tokens = 0
        self.output_tokens = 0
        self.calls = 0

    def add_message(self, message: object) -> None:
        usage = getattr(message, "usage_metadata", None) or {}
        if not usage:
            meta = getattr(message, "response_metadata", None) or {}
            usage = meta.get("token_usage") or meta.get("usage") or {}
        inp = int(
            usage.get("input_tokens")
            or usage.get("prompt_tokens")
            or usage.get("input_token_count")
            or 0
        )
        out = int(
            usage.get("output_tokens")
            or usage.get("completion_tokens")
            or usage.get("output_token_count")
            or 0
        )
        if inp or out:
            self.calls += 1
            self.input_tokens += inp
            self.output_tokens += out

    def add_counts(self, input_tokens: int = 0, output_tokens: int = 0) -> None:
        if input_tokens or output_tokens:
            self.calls += 1
            self.input_tokens += int(input_tokens)
            self.output_tokens += int(output_tokens)

    def snapshot(self) -> dict:
        total = self.input_tokens + self.output_tokens
        usd = (
            self.input_tokens * INPUT_USD_PER_1M + self.output_tokens * OUTPUT_USD_PER_1M
        ) / 1_000_000
        return {
            "framework": self.framework,
            "llm_calls": self.calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": total,
            "estimated_usd": round(usd, 6),
        }


def save_cost_report(rows: list[dict]) -> Path:
    COST_PATH.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    return COST_PATH
