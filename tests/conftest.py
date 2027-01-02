"""Shared fixtures."""

from __future__ import annotations

import socket
from collections.abc import Iterator
from typing import Any

import pytest

from tests.support import db as test_db

#: Names only the cluster or its LAN resolves. A CI runner inside the cluster, or a workstation beside it, resolves
#: them to the live apps.
CLUSTER_NAMES = (".svc", ".cluster.local", ".hitsai.local")


@pytest.fixture(autouse=True)
def no_live_cluster(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """No test reaches a live app by name, wherever it runs. On 2026-12-30 a miForge test on a cluster-hosted runner
    read the live miServer."""
    real = socket.getaddrinfo

    def refuse(host: Any, *args: Any, **kwargs: Any) -> Any:
        name = host.decode() if isinstance(host, bytes) else host
        if isinstance(name, str) and name.rstrip(".").endswith(CLUSTER_NAMES):
            raise socket.gaierror(socket.EAI_NONAME, f"tests do not reach the cluster: {name}")
        return real(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    yield


@pytest.fixture
async def database_url(worker_id: str) -> str:
    """A per-worker test database URL; the database exists when the fixture returns."""
    url = test_db.worker_url(worker_id)
    await test_db.ensure_database(url, fresh=True)
    return url
