"""ENH-012 O3: the local-model driver runs a suite end to end, and refuses a hosted endpoint."""

from __future__ import annotations

from pathlib import Path

import pytest

from miassist_eval import classes, drivers
from miassist_eval.classes import Refusal
from miassist_eval.drivers.local_openai import LocalOpenAIDriver, check_local
from miassist_eval.fake_model import MODEL_ID, FakeModel
from miassist_eval.servers import serve
from tests.support import suites


def script() -> list[tuple[str, dict]]:
    return [(s.tool, s.arguments) for s in suites.DATASET_STEPS]


async def test_a_local_model_drives_the_suite_to_success(tmp_path: Path) -> None:
    fake = FakeModel(script())
    listener = await serve(fake.app())
    try:
        drv = LocalOpenAIDriver(base_url=f"{listener.url}/v1", model="m-requested")
        s = suites.suite(tmp_path, client="local_openai")
        s.plan.tier = "1b"
        s.driver = drv
        result = await s.run()
    finally:
        await listener.stop()
    assert result.refused is None
    rec = result.records[0]
    assert rec["outcome"] == "success", rec["cls"]
    # Every call the model asked for reached the apps, once each, with its arguments.
    assert rec["calls"]["total"] == 3
    # The payload: the requested model, the goal's own phrasing, and the LIVE tools/list.
    first = fake.requests[0]
    assert first["model"] == "m-requested"
    assert first["messages"][0]["content"] == s.goal_set.goal("dataset-refund")["phrasings"]["a"]
    offered = {t["function"]["name"] for t in first["tools"]}
    assert offered == {"list_sets", "build_set", "read_version", "call_app"}
    # Tool results go back to the model; the final turn is text, then nudged with the fixed reply.
    assert fake.requests[3]["messages"][-1]["role"] == "tool"
    assert fake.requests[4]["messages"][-1]["content"] == s.goal_set.fixed_replies["continue"]
    assert rec["model"]["served"] == MODEL_ID
    assert rec["tokens"]["input"] == 100 * len(fake.requests)
    assert rec["tokens"]["reported"]["input"] is True
    # The model ended in text three times past the work; each got the fixed "continue" reply.
    assert rec["user_nudges"] == 3


@pytest.mark.parametrize(
    "url",
    ["https://api.openai.com/v1", "https://api.anthropic.com/v1", "http://8.8.8.8/v1", "ftp://x"],
)
def test_a_hosted_endpoint_is_refused(url: str) -> None:
    with pytest.raises(Refusal) as err:
        check_local(url)
    assert err.value.cls == classes.HOSTED_ENDPOINT_REFUSED


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000/v1",
        "http://192.168.244.52/v1",
        "http://k8s-miserver.hitsai.local/v1",
        "http://localhost:11434/v1",
    ],
)
def test_a_lan_endpoint_is_allowed(url: str) -> None:
    assert check_local(url) == url


async def test_a_suite_pointed_at_a_hosted_endpoint_records_zero_runs(tmp_path: Path) -> None:
    s = suites.suite(tmp_path, client="local_openai")
    s.plan.tier = "1b"
    s.driver = LocalOpenAIDriver(base_url="https://api.openai.com/v1", model="gpt")
    result = await s.run()
    assert result.refused is not None and result.refused.cls == classes.HOSTED_ENDPOINT_REFUSED
    assert result.records == [] and list(s.out_dir.glob("r-*")) == []


def test_the_live_registry_builds_the_local_driver() -> None:
    assert drivers.REGISTRY["local_openai"] is LocalOpenAIDriver
    assert LocalOpenAIDriver.paid is False


APR = "apr_" + "0" * 24


def _approval(seq: int, status: str) -> dict:
    from tests.support import harness

    return harness.record(
        seq,
        "midataworks",
        "GET",
        f"/api/v1/approvals/{APR}",
        "/api/v1/approvals/{approval_id}",
        200,
        {
            "archived_at": None,
            "archived_by": None,
            "archive_reason": None,
            "id": APR,
            "action": "publish",
            "target": "evalfx-v1",
            "summary": "s",
            "payload": {},
            "request_digest": "d",
            "requested_by": "agent:miassist",
            "status": status,
            "expires_at": "2026-11-17T09:00:00Z",
            "decided_by": None,
            "decided_at": None,
            "reason": None,
            "result_kind": None,
            "result_id": None,
            "error": None,
            "created_at": "2026-11-16T09:00:00Z",
            "approval": {},
        },
    )


async def test_a_pending_approval_is_released_before_the_next_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """FR-002.20 (unpinned before O3: removing the release line left the suite green). The
    approval id must match miDataworks' ``apr_`` pattern, which the evalfx fixture list does not
    carry, so the take-write id filter is bypassed for this hand-written take only."""
    import json

    from miassist_eval import allowed
    from miassist_eval.drivers.scripted import Step

    monkeypatch.setattr(allowed, "take_findings", lambda doc, allowed_set: [])

    read = Step(
        "call_app", {"app": "midataworks", "method": "GET", "path": f"/api/v1/approvals/{APR}"}
    )
    s = suites.suite(
        tmp_path,
        records=[_approval(0, "pending"), _approval(1, "pending"), _approval(2, "executed")],
        steps=[read, read, read],
    )
    result = await s.run()
    assert result.refused is None, result.refused
    run_dir = s.out_dir / result.records[0]["run_id"]
    calls = json.loads((run_dir / "transcript.json").read_text())["calls"]
    # The replay advances one answer per read; without the release it holds at "pending".
    assert len(calls) == 3
    assert '"pending"' in calls[0]["text"]
    assert '"executed"' in calls[2]["text"]
