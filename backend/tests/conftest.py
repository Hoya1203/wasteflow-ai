from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.engine import WasteFlowEngine  # noqa: E402


@pytest.fixture(scope="session")
def engine() -> WasteFlowEngine:
    return WasteFlowEngine()


@pytest.fixture(scope="session")
def banquet(engine):
    return engine.plan("gwangalli-banquet")
