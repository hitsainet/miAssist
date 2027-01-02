"""The steering playbook relays miServer's ``error.next`` through FR-25 (found 2026-12-28: the
mapping had no production caller). Two of its miServer paths: the shared read (``get``), and the
cluster import; each refusal carries ``next``, and the person reads the mapped words, never the
miServer tool name."""

from __future__ import annotations

import httpx

from miassist.results.miserver_hints import load_hints
from tests.playbooks.steering.support import Session
from tests.playbooks.steering.test_steering import saved


def refusing(next_tool: str):  # type: ignore[no-untyped-def]
    def answer(_r: object) -> httpx.Response:
        error = {"code": "MODEL_NOT_RESIDENT", "message": "refused", "details": {}}
        error["next"] = next_tool
        return httpx.Response(409, json={"success": False, "data": None, "error": error})

    return answer


def fix_line(result: object) -> str:
    assert result.is_error, result.content  # type: ignore[attr-defined]
    text = str(result.content[0].text)  # type: ignore[attr-defined]
    assert "miserver_" not in text
    return text.splitlines()[1]


async def test_a_refused_read_relays_the_mapped_words() -> None:
    async with Session() as s:
        profile = await saved(s)
        s.sv.on("GET", "/api/clusters", refusing("miserver_deactivate_cluster"))
        result = await s.call("miassist_steering_serve", {"cluster": profile, "prompt": "Hello"})
        assert len(s.log("miserver", "GET", "/api/clusters")) == 1
    words = load_hints()["miserver_deactivate_cluster"]["words"]
    assert fix_line(result) == f"fix: {words}"


async def test_a_refused_import_relays_the_mapped_words() -> None:
    async with Session() as s:
        profile = await saved(s)
        s.sv.on("POST", "/api/clusters/import", refusing("miserver_load_model"))
        result = await s.call("miassist_steering_serve", {"cluster": profile, "prompt": "Hello"})
        assert len(s.log("miserver", "POST", "/api/clusters/import")) == 1
    words = load_hints()["miserver_load_model"]["words"]
    assert fix_line(result) == f"fix: {words}"
