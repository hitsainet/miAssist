"""Fast task polls for the steering playbook's tests."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from miassist.playbooks.steering import actions
from miassist.vendored import requests
from tests.playbooks.steering.support import KEY
from tests.support import shapes
from tests.support.memory_store import MemoryStore

GPU_SCHEMAS = Path(__file__).with_name("gpu_request_schemas.json")


@pytest.fixture(autouse=True)
def quick_polls(monkeypatch: pytest.MonkeyPatch) -> None:
    """A poll window of five polls on a VIRTUAL clock: each sleep advances it by the interval and waits for
    nothing. A wall-clock window of 50 ms let a loaded CI runner time out a task that finishes on its 4th read.
    """
    monkeypatch.setattr(actions, "POLL_WINDOW_S", 0.05)
    monkeypatch.setattr(actions, "POLL_INTERVAL_S", 0.01)
    now = [0.0]

    async def virtual_sleep(seconds: float) -> None:
        now[0] += seconds

    monkeypatch.setattr(actions, "_clock", lambda: now[0])
    monkeypatch.setattr(actions, "_sleep", virtual_sleep)


@pytest.fixture(autouse=True)
def gpu_request_schemas(monkeypatch: pytest.MonkeyPatch) -> None:
    """The test registry's GPU routes need their request schemas in Core's lookup (production lists
    only registered file-first routes; the GPU routes register after 045's rows land)."""
    table: dict[str, Any] = {**requests._table(), **json.loads(GPU_SCHEMAS.read_text())["routes"]}
    monkeypatch.setattr(requests, "_table", lambda: table)


@pytest.fixture(autouse=True)
def answers_are_the_apps() -> Iterator[None]:
    """Every answer the fake miWorkbench and miServer give is one they can give (R1 review fixes
    OR1-pb-2 to OR1-pb-5, 2026-11-16; ``tests/support/shapes.py``)."""
    shapes.collected()
    yield
    found = shapes.collected()
    assert not found, "fake answers the apps never give:\n" + "\n".join(found[:20])


@pytest.fixture
def keyed(monkeypatch: pytest.MonkeyPatch) -> Iterator[MemoryStore]:
    """A personal key for the in-process session, so the tools resolve the level and record
    progress as behind ``/p/<key>/mcp`` (ENH-012 acceptance). Patched where ``request_key`` reads
    it (``tools.core.key_from_scope``), never ``request_key`` itself: a playbook module imported
    for the first time inside the test would bind the patched name for the rest of the session
    (it leaked into the harness's detector rows when patched at ``request_key``)."""
    from miassist.tools import core as core_tools

    monkeypatch.setattr(core_tools, "key_from_scope", lambda _scope: KEY)
    yield MemoryStore()
