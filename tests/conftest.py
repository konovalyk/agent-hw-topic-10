"""Корінь проєкту на шляху імпорту і скидання mock-сховища."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def _disable_remote_tracing():
    import os

    os.environ["LANGSMITH_TRACING"] = "false"
    os.environ["LANGCHAIN_TRACING_V2"] = "false"
    os.environ["DEEPTEAM_TELEMETRY_OPT_OUT"] = "YES"


@pytest.fixture(autouse=True)
def _reset_mcp_store():
    from mcp_server import reset_store

    reset_store()
    yield
    reset_store()
