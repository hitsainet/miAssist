"""Start the server under test (FR-002.15, FR-002.23, FR-002.35, FR-002.36; FTID §3.13).

- miAssist: Foundation's entry point, ``python -m miassist``, as a subprocess with ``MIASSIST_APPS``
  naming each replay or recorder listener (A5), and a fresh per-person key per run (PADR ADR-010).
  It is reached at ``/p/{key}/mcp``. The harness never imports the server package (FR-002.1).
- Baseline: three ``docker run`` of the digests in ``clients.lock.yaml``; a tag is refused. Each
  container binds its own loopback port (``MCP_HOST``/``MCP_PORT``) on the host network, so the three
  never collide, and is stopped by name. Running it needs Docker and the pinned digests (FTASKS 8.1).

Both factories run here with no paid access: neither reads a model key.
"""

from __future__ import annotations

import asyncio
import base64
import os
import secrets
import socket
import sys
import tempfile
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import yaml

from miassist_eval import classes
from miassist_eval.classes import Refusal

EVAL_ROOT = Path(__file__).resolve().parents[1]
CLIENTS_LOCK = EVAL_ROOT / "clients.lock.yaml"
BASELINE_COMMANDS = {
    # miWorkbench/k8s/base/mcp.yaml:32; miForge/gitops/pilot/mcp.yaml:51; miDataworks' manifest.
    "miworkbench": ["python", "-m", "src.mcp_server"],
    "midataworks": ["python", "-m", "src.mcp_server"],
    "miforge": ["python", "-m", "mcp_server"],
}
BASELINE_AGENT = "agent:eval-baseline"


def fresh_key() -> str:
    """PADR ADR-010's format: 16 random bytes, 26 lowercase base32 characters without padding."""
    return base64.b32encode(secrets.token_bytes(16)).decode().rstrip("=").lower()


#: Inherited variables the server under test must never see: an operator shell's MIASSIST_* (a live
#: app URL, a database) or POSTGRES_* would point the run at real apps or data instead of the replay.
_SCRUBBED_PREFIXES = ("MIASSIST_", "POSTGRES_")


def miassist_env(app_urls: Mapping[str, str], base: Mapping[str, str]) -> dict[str, str]:
    """The server's environment (A5), in Core's own form (``miassist.config``): ``MIASSIST_APPS`` is
    the comma list of app ids and each app's listener is ``MIASSIST_<APP>_URL``. Inherited
    ``MIASSIST_*``/``POSTGRES_*`` variables in ``base`` are dropped first."""
    env = {k: v for k, v in base.items() if not k.startswith(_SCRUBBED_PREFIXES)}
    env["MIASSIST_APPS"] = ",".join(sorted(app_urls))
    for app, url in sorted(app_urls.items()):
        env[f"MIASSIST_{app.upper()}_URL"] = url
    return env


def miassist_endpoint(base_url: str, key: str) -> str:
    return f"{base_url.rstrip('/')}/p/{key}/mcp"


def baseline_images(lock: Path = CLIENTS_LOCK) -> dict[str, str]:
    """The baseline images, by digest only: a tag in place of a digest is refused (FTASKS 5.2)."""
    data = yaml.safe_load(lock.read_text(encoding="utf-8")) or {}
    images: dict[str, str] = {}
    for app, ref in (data.get("baseline_images") or {}).items():
        if not ref or "@sha256:" not in str(ref):
            raise Refusal(classes.CLIENT_NOT_STARTED, f"{app}: {ref!r} is not pinned by digest")
        images[app] = str(ref)
    return images


def baseline_run_args(
    app: str, image: str, run_id: str, token: str, backend_env: Mapping[str, str]
) -> list[str]:
    env = {**backend_env, "MCP_AUTH_TOKEN": token}
    if app in ("midataworks", "miforge"):
        env["MCP_AGENT_IDENTITY"] = BASELINE_AGENT
    argv = ["docker", "run", "--rm", "-d", "--name", f"eval-{run_id}-{app}", "--network", "host"]
    for k, v in sorted(env.items()):
        argv += ["-e", f"{k}={v}"]
    return [*argv, image, *BASELINE_COMMANDS[app]]


@dataclass
class Started:
    url: str
    info: dict[str, Any] = field(default_factory=dict)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
        return port


async def wait_ready(
    url: str,
    alive: Callable[[], bool],
    timeout_s: float,
    what: str,
    log: Path | None = None,
) -> None:
    """Poll ``url`` until it answers any HTTP status; refuse ``client_not_started`` if the process
    exits first or the time runs out."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_s
    async with httpx.AsyncClient(timeout=2.0) as client:
        while loop.time() < deadline:
            if not alive():
                raise Refusal(
                    classes.CLIENT_NOT_STARTED, f"{what} exited before it was ready{_tail(log)}"
                )
            try:
                await client.get(url)
                return
            except httpx.TransportError:
                await asyncio.sleep(0.2)
    raise Refusal(
        classes.CLIENT_NOT_STARTED, f"{what} not ready after {timeout_s:.0f} s{_tail(log)}"
    )


def _tail(log: Path | None, lines: int = 20) -> str:
    """The server's last output lines, so a refusal says why it exited."""
    if log is None or not log.is_file():
        return ""
    text = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-lines:]
    return "; server output:\n" + "\n".join(text) if text else ""


def miassist_factory(
    base_env: Mapping[str, str] | None = None,
    *,
    python: str | None = None,
    ready_timeout_s: float = 60.0,
    log_dir: Path | None = None,
) -> Callable[[Mapping[str, str]], Awaitable[tuple[str, Callable[[], Awaitable[None]]]]]:
    """FTASKS 5.3: start Core's server, ``python -m miassist``, as a subprocess against the replay
    listeners, on a free loopback port, with a fresh per-person key per start (ADR-010). Returns
    ``(http://127.0.0.1:<port>/p/<key>/mcp, stop)``. No database is needed: the settings store
    degrades to ``unavailable`` and the tools still serve. The harness never imports ``miassist``.
    """
    inherited = dict(os.environ if base_env is None else base_env)
    # The server runs from its own interpreter (MIASSIST_SERVER_PYTHON), never the harness's venv.
    python = python or os.environ.get("MIASSIST_SERVER_PYTHON") or sys.executable

    async def start(app_urls: Mapping[str, str]) -> tuple[str, Callable[[], Awaitable[None]]]:
        port = free_port()
        env = miassist_env(app_urls, inherited)
        env.update({"MIASSIST_HOST": "127.0.0.1", "MIASSIST_PORT": str(port)})
        logs = log_dir or Path(tempfile.mkdtemp(prefix="miassist-sut-"))
        logs.mkdir(parents=True, exist_ok=True)
        log_path = logs / f"miassist-{port}.log"
        log = log_path.open("wb")
        proc = await asyncio.create_subprocess_exec(
            python, "-m", "miassist", env=env, stdout=log, stderr=asyncio.subprocess.STDOUT
        )

        async def stop() -> None:
            if proc.returncode is None:
                proc.terminate()
                try:
                    await asyncio.wait_for(proc.wait(), 10)
                except TimeoutError:
                    proc.kill()
                    await proc.wait()
            log.close()

        base = f"http://127.0.0.1:{port}"
        try:
            await wait_ready(
                f"{base}/health",
                lambda: proc.returncode is None,
                ready_timeout_s,
                "miassist",
                log_path,
            )
        except BaseException:
            await stop()
            raise
        return miassist_endpoint(base, fresh_key()), stop

    return start


#: ``async (argv) -> exit code``: runs one docker command (tests inject a recorder).
DockerRun = Callable[[Sequence[str]], Awaitable[int]]


async def _docker(argv: Sequence[str]) -> int:
    proc = await asyncio.create_subprocess_exec(
        *argv, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
    )
    return await proc.wait()


@dataclass
class Baseline:
    """The three started baseline servers: each app's MCP URL and bearer token, and ``stop``."""

    urls: dict[str, str]
    tokens: dict[str, str]
    stop: Callable[[], Awaitable[None]]


BACKEND_URL_VARS = {
    "miworkbench": "MIWORKBENCH_API_URL",
    "midataworks": "DATAWORKS_API_URL",
    "miforge": "MIFORGE_API_URL",
}


async def start_baseline(
    app_urls: Mapping[str, str],
    run_id: str,
    *,
    images: Mapping[str, str] | None = None,
    docker: DockerRun = _docker,
    ready: Callable[[str, Callable[[], bool], float, str], Awaitable[None]] = wait_ready,
    ready_timeout_s: float = 120.0,
) -> Baseline:
    """FTASKS 5.2: three ``docker run`` of the pinned digests, each on its own loopback port with a
    random bearer token, its backend URL at that app's listener; stopped by name (``docker rm -f``)
    even when a later start fails. A tag in place of a digest is refused before anything starts."""
    pinned = dict(images) if images is not None else baseline_images()
    for app, ref in pinned.items():
        if "@sha256:" not in ref:
            raise Refusal(classes.CLIENT_NOT_STARTED, f"{app}: {ref!r} is not pinned by digest")
    started: list[str] = []

    async def stop() -> None:
        for name in reversed(started):
            await docker(["docker", "rm", "-f", name])
        started.clear()

    urls: dict[str, str] = {}
    tokens: dict[str, str] = {}
    try:
        for app in sorted(pinned):
            port, token = free_port(), secrets.token_urlsafe(24)
            env = {
                BACKEND_URL_VARS[app]: app_urls[app],
                "MCP_HOST": "127.0.0.1",
                "MCP_PORT": str(port),
            }
            argv = baseline_run_args(app, pinned[app], run_id, token, env)
            name = argv[argv.index("--name") + 1]
            if await docker(argv) != 0:
                raise Refusal(classes.CLIENT_NOT_STARTED, f"docker run {app} failed")
            started.append(name)
            url = f"http://127.0.0.1:{port}/mcp"
            await ready(url, lambda: True, ready_timeout_s, f"baseline {app}")
            urls[app], tokens[app] = url, token
    except BaseException:
        await stop()
        raise
    return Baseline(urls=urls, tokens=tokens, stop=stop)
