"""A 401 from an app is ``unavailable`` with the reason, and ``miassist_status`` says how each app is
reached (007 FTDD §2.1, §2.2; ENH-015 BR-13 under decision ENH015-D7-VOID, 2026-12-01).

miAssist reaches every app over its REST API with the agent header only and holds no app
credential (PADR ADR-015). ENH-015 puts client approval on the apps' MCP transport. If an app's
401 ever reached a REST route miAssist calls, the person must hear "unavailable" with the reason,
never a generic app error and never silence.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from mcp import Client

from miassist.adapters.base import (
    CREDENTIAL,
    CREDENTIAL_REQUIRED,
    HEADERS,
    REACHED_OVER,
    AppClient,
    AppError,
    GateClass,
    RawAnswer,
    Route,
    Unavailable,
)
from miassist.results.app_answers import classify
from tests.support.fake_apps import FakeApp, all_fakes
from tests.support.servers import make_server, mark_reachable

APPS = tuple(HEADERS)
ROUTE = Route("miforge.fixture_read", "miforge", "GET", "/api/v1/runs", GateClass.READ, "fixture")
WWW = {"www-authenticate": 'Bearer resource_metadata="https://h.example.com/.well-known/x"'}


def raw(status: int, body: Any = None, headers: dict[str, str] | None = None) -> RawAnswer:
    return RawAnswer(status, headers or {}, body, "" if body is None else json.dumps(body))


# -- T-1: classify ------------------------------------------------------------------------------


@pytest.mark.parametrize("app", APPS)
@pytest.mark.parametrize(
    ("body", "headers"),
    [
        (None, {}),
        (None, WWW),
        ({"error": {"code": "unauthorized", "message": "no"}}, WWW),
        ({"detail": "Not authenticated"}, {}),
    ],
    ids=["bare", "www-authenticate", "error-envelope", "detail"],
)
def test_401_is_unavailable_with_the_reason(app: str, body: Any, headers: dict[str, str]) -> None:
    answer = classify(app, ROUTE, raw(401, body, headers))
    assert answer == Unavailable(app, CREDENTIAL_REQUIRED)


@pytest.mark.parametrize("status", [400, 403, 404, 409, 422, 500])
def test_other_refusals_stay_app_errors(status: int) -> None:
    """Only 401 means "a credential is missing": an agent refusal (403) is the app's answer."""
    answer = classify("miforge", ROUTE, raw(status, {"error": {"code": "x", "message": "m"}}))
    assert isinstance(answer, AppError)


def test_the_reason_names_401_and_rest() -> None:
    assert CREDENTIAL_REQUIRED.startswith("HTTP 401")
    assert "REST" in CREDENTIAL_REQUIRED and "holds none" in CREDENTIAL_REQUIRED


# -- T-5: the health probe ----------------------------------------------------------------------


async def test_health_401_reports_the_reason() -> None:
    transport = httpx.MockTransport(lambda _r: httpx.Response(401, headers=WWW))
    client = AppClient("miforge", "http://miforge.test", guards=None, transport=transport)  # type: ignore[arg-type]
    try:
        assert await client.probe_health(1.0) == (False, CREDENTIAL_REQUIRED)
    finally:
        await client.aclose()


async def test_health_other_status_unchanged() -> None:
    transport = httpx.MockTransport(lambda _r: httpx.Response(403))
    client = AppClient("miforge", "http://miforge.test", guards=None, transport=transport)  # type: ignore[arg-type]
    try:
        assert await client.probe_health(1.0) == (False, "HTTP 403")
    finally:
        await client.aclose()


# -- T-2: through the real server ---------------------------------------------------------------


def asks_for_credential(fake: FakeApp) -> httpx.MockTransport:
    """``fake`` with every route but ``/api/health`` answering 401, as an app would if its
    ENH-015 middleware covered ``/api/`` by mistake. Every request is still recorded."""

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/health":
            return fake.handle(request)
        fake.handle(request)
        return httpx.Response(401, headers=WWW, json={"detail": "Not authenticated"})

    return httpx.MockTransport(handle)


@pytest.mark.parametrize("app", APPS)
async def test_overview_answers_unavailable_and_marks_the_app(app: str) -> None:
    fakes = all_fakes()
    target = fakes[app]
    fakes[app] = _Wrapped(target)  # type: ignore[assignment]
    mcp, deps = make_server(APPS, fakes)
    await mark_reachable(deps)
    target.requests.clear()
    async with Client(mcp) as client:
        result = await client.call_tool("miassist_overview", {"app": app})
        structured = result.structured_content
        assert structured is not None
        assert structured["unavailable"] == app
        assert structured["reason"] == CREDENTIAL_REQUIRED
        # one request reached the app; the detector then holds it unreachable with the reason
        assert len(target.requests) == 1
        assert deps.runtime.detector.unreachable_reason(app) == CREDENTIAL_REQUIRED
        again = await client.call_tool("miassist_overview", {"app": app})
        assert again.structured_content is not None
        assert again.structured_content["reason"] == CREDENTIAL_REQUIRED
        assert len(target.requests) == 1, "a second call must not reach an app marked unavailable"
        status = await client.call_tool("miassist_status", {})
    assert status.structured_content is not None
    entry = {e["app"]: e for e in status.structured_content["data"]["installed"]}[app]
    assert entry["state"] == "unreachable"
    assert entry["reason"] == CREDENTIAL_REQUIRED


class _Wrapped(FakeApp):
    """A FakeApp whose transport answers 401 on every route but health (shares the records)."""

    def __init__(self, inner: FakeApp) -> None:
        self.__dict__.update(inner.__dict__)
        self._inner = inner

    def transport(self) -> httpx.MockTransport:
        return asks_for_credential(self._inner)


# -- T-3: how each app is reached ---------------------------------------------------------------


async def test_status_reports_rest_and_no_credential_for_every_app() -> None:
    fakes = all_fakes()
    mcp, deps = make_server(APPS, fakes)
    await mark_reachable(deps)
    async with Client(mcp) as client:
        status = await client.call_tool("miassist_status", {})
    assert status.structured_content is not None
    installed = status.structured_content["data"]["installed"]
    assert [e["app"] for e in installed] == list(APPS)
    for entry in installed:
        assert entry["reached_over"] == "rest" == REACHED_OVER, entry
        assert entry["credential"] == "none" == CREDENTIAL, entry


async def test_no_request_carries_a_credential() -> None:
    """What ``credential: none`` claims: no request to any app carries an ``Authorization`` header
    or a cookie. Walked over every request a status, a guide and every overview make."""
    fakes = all_fakes()
    mcp, deps = make_server(APPS, fakes)
    await mark_reachable(deps)
    async with Client(mcp) as client:
        await client.call_tool("miassist_status", {})
        await client.call_tool("miassist_guide", {})
        for app in APPS:
            await client.call_tool("miassist_overview", {"app": app})
    seen = 0
    for app, fake in fakes.items():
        name, value = HEADERS[app]
        for request in fake.requests:
            seen += 1
            lowered = {k.lower(): v for k, v in request.headers.items()}
            assert "authorization" not in lowered, (app, request.path)
            assert "cookie" not in lowered, (app, request.path)
            assert lowered[name.lower()] == value
    # the health probes plus at least one overview read per app
    assert seen >= 2 * len(APPS)


@pytest.mark.parametrize("header", ["Authorization", "Cookie"])
def test_every_fake_refuses_a_credential(header: str) -> None:
    """The suite-wide guard: every test's fake app refuses a request carrying a credential, so a
    playbook route that ever sent one goes red wherever it is exercised (control C9)."""
    fake = FakeApp("miforge")
    request = httpx.Request(
        "GET",
        "http://miforge.test/api/health",
        headers={"X-Miforge-Agent": "agent:miassist", header: "x"},
    )
    response = fake.handle(request)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "credential_sent"
