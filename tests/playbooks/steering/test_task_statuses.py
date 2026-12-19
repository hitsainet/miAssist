"""Every steering task status miWorkbench sends, and none it does not (ENH-013 006-3, FTASKS 5.6).

The values are the ``SteeringTaskStatus.status`` enum of miWorkbench's vendored answer contract
(``docs/schemas/miworkbench-answers-v1.json``). Before 2026-11-28 ``TASK_RUNNING`` also held
``queued`` and ``running`` and ``TASK_FAILED`` held ``failed``; miWorkbench sends none of them for a
steering task, and ``task_status`` now fails closed on each (control W-S1).
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from miassist.errors import MiAssistError
from miassist.playbooks.steering.actions import TASK_DONE, sweep_outcome, task_status
from miassist.playbooks.steering.flow import TASK_FAILED, TASK_RUNNING
from tests.support import response_shapes as rs

RESULT = ("miworkbench", "GET", "/api/v1/steering/async/result/{task_id}", 200)
STATUSES: list[str] = rs.at(rs.schema_for(*RESULT), "status", "status")["enum"]
CTX: Any = SimpleNamespace(w=lambda key, **_: key)


def answer(status: str) -> dict[str, Any]:
    return {"task_id": "t", "status": {"task_id": "t", "status": status, "error": None}}


@pytest.mark.parametrize("status", STATUSES)
def test_every_status_miworkbench_sends_is_read(status: str) -> None:
    assert task_status(CTX, "t", answer(status)) == (status, None)
    assert sum(status in s for s in (TASK_RUNNING, TASK_FAILED, TASK_DONE)) == 1


@pytest.mark.parametrize("status", ["queued", "running", "failed", "done"])
def test_a_status_miworkbench_never_sends_is_unreadable(status: str) -> None:
    assert status not in STATUSES
    with pytest.raises(MiAssistError) as caught:
        task_status(CTX, "t", answer(status))
    assert caught.value.code == "task_unreadable"


#: What each status means, from miWorkbench's own route (``api/v1/endpoints/steering.py``
#: ``get_steering_task_result``: its docstring and Celery ``status_map``, where an unknown state
#: and ``RETRY`` read ``pending``): ``revoked`` is a cancelled task. The partition row only holds
#: the union, so a status moved to the wrong set passed it (control S4d, train M-2 review,
#: 2026-11-29: ``revoked`` read as still running, a cancelled sweep waited on for ever).
MEANS = {
    "pending": TASK_RUNNING,
    "started": TASK_RUNNING,
    "progress": TASK_RUNNING,
    "success": TASK_DONE,
    "failure": TASK_FAILED,
    "revoked": TASK_FAILED,
}


def test_each_status_is_read_as_what_miworkbench_means() -> None:
    assert sorted(MEANS) == sorted(STATUSES)
    for status, bucket in MEANS.items():
        assert status in bucket, status


@pytest.mark.parametrize("status", ["failure", "revoked"])
def test_a_failed_or_cancelled_sweep_ends_as_failed(status: str) -> None:
    with pytest.raises(MiAssistError) as caught:
        sweep_outcome(CTX, answer(status), {"task_id": "t"}, {"feature_id": "f"}, "more")
    assert caught.value.code == "sweep_failed"
