"""The detector deploy relays miServer's ``error.next`` through FR-25 (found 2026-12-28: the
mapping had no production caller). miServer refuses an import past its probe catalogue limit with
409 ``CATALOGUE_LIMIT`` and ``next: miserver_delete_probe`` (``core/errors.py``
``CatalogueLimitError``); the person reads the mapped words, never the miServer tool name."""

from __future__ import annotations

import httpx

from miassist.results.miserver_hints import load_hints
from tests.playbooks.detector_probe.fakes import KEY
from tests.playbooks.detector_probe.journey import journey
from tests.playbooks.detector_probe.test_deploy import judged


def catalogue_full(_r: object) -> httpx.Response:
    error = {
        "code": "CATALOGUE_LIMIT",
        "message": "the probe catalogue is full",
        "details": {},
        "next": "miserver_delete_probe",
    }
    return httpx.Response(409, json={"success": False, "data": None, "error": error})


def test_an_import_refusal_relays_the_mapped_words() -> None:
    world = judged()
    with journey(world=world) as j:
        first = j.data("miassist_detector_deploy", {"key": KEY})
        world.approve(first["approval"]["id"])
        j.fakes["miserver"].on("POST", "/api/probes/import", catalogue_full)
        result = j.call("miassist_detector_deploy", first["approval"]["call_again_with"]["args"])
        imports = [r for r in j.fakes["miserver"].requests if r.path == "/api/probes/import"]
    assert result["isError"] is True and len(imports) == 1
    text = result["content"][0]["text"]
    assert text.splitlines()[1] == "fix: " + load_hints()["miserver_delete_probe"]["words"]
    assert "miserver_" not in text
