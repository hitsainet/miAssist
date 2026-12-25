"""Every value miDataworks sends for the fields the dataset playbook reads (ENH-013 006-2, FTASKS 4.6).

The values come from miDataworks' vendored answer contract (``docs/schemas/
midataworks-answers-v1.json``). Until train M-4 the token tier was a plain string there and its values
came from ``tests/support/untyped_values.py``; miDataworks' revision 3 (train CL) enumerates it
(``SourceOut.token_tier``, nullable), so it is read from the contract too. Before 2026-11-28 ``PUBLISHING`` held
``running``, ``COMPLETE`` held ``complete``, ``done`` and ``succeeded``, and ``SHOWABLE_TIERS`` held
``anonymous``: values miDataworks never sends.
"""

from __future__ import annotations

from typing import Any

import pytest

from miassist.adapters.midataworks import showable
from miassist.playbooks.dataset.actions import _publish_state
from miassist.playbooks.dataset.checks import run_complete
from tests.support import answer_contracts as ac


def enum(route: str, field: str) -> list[str]:
    """The field's ``enum``, through a nullable ``anyOf`` (the token tier is ``[enum, null]``)."""
    method, template = route.split(" ", 1)
    node = ac.resolved("midataworks", method, template, 200)["properties"][field]
    values: list[str] = [
        v for b in [node, *node.get("anyOf", [])] for v in b.get("enum", []) if v is not None
    ]
    assert values
    return values


PUBLISH = enum("GET /api/v1/publishes/{publish_id}", "status")
CHECK_RUN = enum("GET /api/v1/publish-check-runs/{check_run_id}", "status")
TIERS = enum("GET /api/v1/sources/{source_id}", "token_tier")
PUBLISH_STATE = {
    "queued": "publishing",
    "checking": "publishing",
    "uploading": "publishing",
    "verifying": "publishing",
    "published": "published",
    "no_change": "published",
    "refused": "failed",
    "verification_failed": "failed",
    "failed": "failed",
    "cancelled": "failed",
}


def test_the_tiers_are_the_contracts_whole_set() -> None:
    """``TIERS`` is every tier the contract declares (read again through the enum walker the enum
    rows use), so a narrower read cannot drop the one showable tier unseen (control U-7, M-4)."""
    from tests.contract.test_answer_enums import enum_at

    shape = ac.resolved("midataworks", "GET", "/api/v1/sources/{source_id}", 200)
    assert set(TIERS) == enum_at(shape, "/token_tier") and "none" in TIERS


def test_the_table_names_every_publish_status() -> None:
    assert sorted(PUBLISH_STATE) == sorted(PUBLISH) and "running" not in PUBLISH


@pytest.mark.parametrize("status", PUBLISH)
def test_every_publish_status_reads_as_its_state(status: str) -> None:
    assert _publish_state({"status": status}) == PUBLISH_STATE[status]


@pytest.mark.parametrize("status", CHECK_RUN)
def test_only_a_completed_check_run_is_finished(status: str) -> None:
    assert run_complete({"status": status}) is (status == "completed")


@pytest.mark.parametrize("status", ["complete", "done", "succeeded"])
def test_a_status_midataworks_never_sends_is_not_finished(status: str) -> None:
    assert status not in CHECK_RUN and run_complete({"status": status}) is False


@pytest.mark.parametrize("tier", [*TIERS, "anonymous"])
def test_only_a_source_imported_without_a_credential_is_showable(tier: str) -> None:
    source: dict[str, Any] = {"token_tier": tier, "gated": None}
    assert showable(source) is (tier == "none")
