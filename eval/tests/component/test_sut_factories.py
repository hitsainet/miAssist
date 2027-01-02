"""FTASKS 5.2 and 5.3: the server-under-test factories, started for real (5.3) or with a recording
docker runner (5.2). No paid access, no model key.

Wiring: ``cli.build_run_suite`` must hand the suite the REAL miAssist factory, so ``run`` starts
Core's server and lists ITS tools (asserted from the live ``tools/list``, not by import).
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Sequence

import httpx
import pytest
from starlette.applications import Starlette

from miassist_eval import classes, cli, sut
from miassist_eval.classes import Refusal
from miassist_eval.servers import serve

DIGEST = "@sha256:" + "a" * 64


async def _listener():
    return await serve(Starlette())


async def _tools(url: str) -> list[str]:
    from mcp import Client

    async with Client(url) as client:
        return [t.name for t in (await client.list_tools()).tools]


async def test_miassist_starts_against_the_listeners_and_stops(tmp_path) -> None:
    listener = await _listener()
    live = "http://k8s-miworkbench.hitsai.local"
    try:
        start = sut.miassist_factory(
            {
                "PATH": "/usr/bin:/bin",
                "MIASSIST_APPS": "miworkbench",
                "MIASSIST_MIWORKBENCH_URL": live,
            },
            log_dir=tmp_path,
        )
        url, stop = await start({"midataworks": listener.url})
        try:
            m = re.fullmatch(r"http://127\.0\.0\.1:(\d+)/p/([a-z2-7]{26})/mcp", url)
            assert m, url
            async with httpx.AsyncClient() as client:
                health = (await client.get(f"http://127.0.0.1:{m.group(1)}/health")).json()
            # Only the listener's app is installed: the inherited live app never reached the server.
            assert set(health["apps"]) == {"midataworks"}
            tools = await _tools(url)
            assert "miassist_guide" in tools
        finally:
            await stop()
        with pytest.raises(httpx.TransportError):
            async with httpx.AsyncClient() as client:
                await client.get(f"http://127.0.0.1:{m.group(1)}/health", timeout=2)
    finally:
        await listener.stop()


async def test_two_starts_get_two_keys(tmp_path) -> None:
    listener = await _listener()
    try:
        start = sut.miassist_factory({"PATH": "/usr/bin:/bin"}, log_dir=tmp_path)
        a, stop_a = await start({"midataworks": listener.url})
        b, stop_b = await start({"midataworks": listener.url})
        await stop_a()
        await stop_b()
        assert a.rsplit("/", 2)[-2] != b.rsplit("/", 2)[-2]
    finally:
        await listener.stop()


async def test_a_server_that_exits_is_refused_with_its_output(tmp_path) -> None:
    fake = tmp_path / "py"
    fake.write_text("#!/bin/sh\necho 'No module named miassist' >&2\nexit 1\n")
    fake.chmod(0o755)
    start = sut.miassist_factory({"PATH": "/usr/bin:/bin"}, python=str(fake), log_dir=tmp_path)
    with pytest.raises(Refusal) as caught:
        await start({"midataworks": "http://127.0.0.1:9"})
    assert caught.value.cls == classes.CLIENT_NOT_STARTED
    assert "No module named miassist" in str(caught.value)


async def test_run_builds_its_suite_on_the_real_miassist_server(tmp_path) -> None:
    args = argparse.Namespace(
        tier="1b",
        surface="miassist",
        client="local_openai",
        goals="dataset-refund",
        take=[f"dataset-refund={tmp_path}"],
        phrasings="a",
        runs=1,
        budget_usd=None,
        cassettes=str(tmp_path),
    )
    suite = cli.build_run_suite(args)
    listener = await _listener()
    try:
        url, stop = await suite.sut({"midataworks": listener.url})
        try:
            assert "miassist_guide" in await _tools(url)
        finally:
            await stop()
    finally:
        await listener.stop()


class Docker:
    def __init__(self, fail_on: str | None = None) -> None:
        self.calls: list[list[str]] = []
        self.fail_on = fail_on

    async def __call__(self, argv: Sequence[str]) -> int:
        self.calls.append(list(argv))
        return 1 if self.fail_on and argv[1] == "run" and self.fail_on in " ".join(argv) else 0


async def _ready(url, alive, timeout, what) -> None:
    return None


def _env(argv: list[str]) -> dict[str, str]:
    return dict(argv[i + 1].split("=", 1) for i, a in enumerate(argv) if a == "-e")


async def test_baseline_starts_three_digests_on_their_own_ports_and_stops_by_name() -> None:
    docker = Docker()
    images = {a: f"hitsai/{a}{DIGEST}" for a in ("miworkbench", "midataworks", "miforge")}
    apps = {a: f"http://127.0.0.1:{i}" for i, a in enumerate(images, start=1)}
    started = await sut.start_baseline(apps, "r1", images=images, docker=docker, ready=_ready)
    runs = [c for c in docker.calls if c[1] == "run"]
    assert len(runs) == 3 and len(docker.calls) == 3
    envs = {c[c.index("--name") + 1]: _env(c) for c in runs}
    ports = {e["MCP_PORT"] for e in envs.values()}
    assert len(ports) == 3
    assert all(e["MCP_HOST"] == "127.0.0.1" for e in envs.values())
    assert envs["eval-r1-midataworks"]["DATAWORKS_API_URL"] == apps["midataworks"]
    assert envs["eval-r1-miworkbench"]["MIWORKBENCH_API_URL"] == apps["miworkbench"]
    assert envs["eval-r1-miforge"]["MIFORGE_API_URL"] == apps["miforge"]
    assert {e["MCP_AUTH_TOKEN"] for e in envs.values()} == set(started.tokens.values())
    assert all(images[a] in next(c for c in runs if f"eval-r1-{a}" in c) for a in images)
    await started.stop()
    assert sorted(c[3] for c in docker.calls if c[1] == "rm") == sorted(envs)


async def test_a_failed_baseline_start_removes_what_already_started() -> None:
    docker = Docker(fail_on="eval-r2-miforge")
    images = {a: f"hitsai/{a}{DIGEST}" for a in ("miworkbench", "midataworks", "miforge")}
    with pytest.raises(Refusal):
        await sut.start_baseline(
            {a: "http://127.0.0.1:1" for a in images},
            "r2",
            images=images,
            docker=docker,
            ready=_ready,
        )
    removed = [c[3] for c in docker.calls if c[1] == "rm"]
    assert removed == ["eval-r2-midataworks"]  # sorted start order: midataworks, then miforge fails


async def test_a_baseline_tag_starts_nothing() -> None:
    docker = Docker()
    with pytest.raises(Refusal) as caught:
        await sut.start_baseline(
            {"miworkbench": "http://127.0.0.1:1"},
            "r3",
            images={"miworkbench": "hitsai/miworkbench:latest"},
            docker=docker,
            ready=_ready,
        )
    assert caught.value.cls == classes.CLIENT_NOT_STARTED
    assert docker.calls == []
