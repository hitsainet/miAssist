"""miServer's ``error.next`` reaches the person through the FR-25 mapping, on the real relay path.

``results/miserver_hints`` mapped every hint, but nothing in production called it (found
2026-12-28): a miServer refusal was relayed with its code and message only, so the mapped step or
words never reached anyone. These tests go through a registered tool (``miassist_approval_status``,
Core's generic relay of a miServer answer) against a fake miServer whose refusal carries ``next``,
and read the rendered error: the mapped miAssist step in ``next:``, or the plain words in ``fix:``,
and never a miServer tool name (FR-19)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from mcp import Client

from miassist.results.miserver_hints import load_hints
from tests.support.fake_apps import all_fakes
from tests.support.servers import make_server, mark_reachable

VENDORED = Path(__file__).resolve().parents[2] / "docs/schemas/next-tool-hints.json"
NAMES: list[str] = json.loads(VENDORED.read_text())["next_tools"]
HINTS = load_hints()


def refusing(next_tool: str) -> httpx.Response:
    """miServer's management refusal (``exception_handlers.py``: ``error.next`` is one name)."""
    error = {"code": "CATALOGUE_LIMIT", "message": "refused", "details": {}, "next": next_tool}
    return httpx.Response(409, json={"success": False, "data": None, "error": error})


async def relayed(next_tool: str) -> tuple[str, int]:
    fakes = all_fakes()
    fakes["miserver"].on("GET", "/api/approvals/{approval_id}", lambda _r: refusing(next_tool))
    mcp, deps = make_server(("miserver",), fakes)
    await mark_reachable(deps)
    fakes["miserver"].requests.clear()
    async with Client(mcp) as client:
        result = await client.call_tool(
            "miassist_approval_status", {"app": "miserver", "approval_id": "ap-1"}
        )
    assert result.is_error, result.content
    calls = [r for r in fakes["miserver"].requests if r.path == "/api/approvals/ap-1"]
    return str(result.content[0].text), len(calls)  # type: ignore[union-attr]


def lines(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines()[1:3]:
        head, _, rest = line.partition(": ")
        out[head] = rest
    return out


@pytest.mark.parametrize("name", NAMES)
async def test_a_miserver_hint_is_relayed_mapped(name: str) -> None:
    text, calls = await relayed(name)
    assert calls == 1
    got = lines(text)
    entry: dict[str, Any] = HINTS[name]
    if "tool" in entry:
        assert json.loads(got["next"]) == [
            {"tool": entry["tool"], "args": dict(entry.get("args", {})), "why": entry["words"]}
        ]
        assert entry["tool"].startswith("miassist_")
    else:
        assert got["fix"] == " ".join(str(entry["words"]).split())
        assert json.loads(got["next"]) == []
    # FR-19: the relayed text never passes on a miServer (or miWorkbench) tool name.
    assert "miserver_" not in text
    assert not any(other in text for other in NAMES), text


async def test_a_mapped_tool_and_mapped_words_both_arrive() -> None:
    """Pinned examples, so a rename of either entry is seen here and not only in the table."""
    step_text, _ = await relayed("miserver_list_probes")
    assert json.loads(lines(step_text)["next"]) == [
        {
            "tool": "miassist_overview",
            "args": {"app": "miserver"},
            "why": "See miServer's probes with miassist_overview.",
        }
    ]
    words_text, _ = await relayed("miserver_load_model")
    assert lines(words_text)["fix"] == "Loading a model is the operator's step in miServer."
