"""The response shapes the playbooks' fakes are checked against (R1 review fix OR1-pb-6 to OR1-pb-9,
2026-11-16; ``tests/support/response_shapes.py``). Since ENH-013 006-4 every shape is an app's vendored
answer contract; the hand-derived records and their tests were removed (FR-006.12).
"""

from __future__ import annotations

from typing import Any

import pytest

from miassist.playbooks.detector_probe.routes import DETECTOR_ROUTES
from tests.support.response_shapes import check, example, fill, schema_for, snapshot


@pytest.mark.parametrize("route", DETECTOR_ROUTES, ids=lambda r: r.id)
def test_every_detector_route_has_the_apps_success_shape(route: Any) -> None:
    """A route 003 calls without a vendored success shape would let its fake invent the answer."""
    op = snapshot(route.app)["paths"][route.path][route.method.lower()]
    success = sorted(s for s in op["responses"] if s.startswith("2"))
    assert success, route.id
    assert any(schema_for(route.app, route.method, route.path, s) is not None for s in success)


SHAPE: dict[str, Any] = {
    "type": "object",
    "properties": {
        "id": {"type": "string"},
        "state": {"enum": ["queued", "completed"]},
        "selection": {
            "anyOf": [
                {"type": "null"},
                {
                    "type": "object",
                    "properties": {"selected": {"type": ["string", "null"]}},
                    "required": ["selected"],
                    "additionalProperties": False,
                },
            ]
        },
        "counts": {"type": "object", "additionalProperties": True},
    },
    "required": ["id", "state", "selection", "counts"],
    "additionalProperties": False,
}


def test_the_check_names_an_invented_a_dropped_and_a_wrong_field() -> None:
    good = {"id": "x", "state": "queued", "selection": {"selected": "p"}, "counts": {"rows": 1}}
    assert check(SHAPE, good) == []
    assert check(SHAPE, {**good, "selected_probe_id": "p"}) == [
        "$.selected_probe_id: invented (the app never sends it)"
    ]
    dropped = {k: v for k, v in good.items() if k != "counts"}
    assert check(SHAPE, dropped) == ["$.counts: dropped (the app always sends it)"]
    assert check(SHAPE, {**good, "state": "refused"})[0].startswith("$.state: 'refused'")
    assert check(SHAPE, {**good, "id": 7})[0].startswith("$.id: int")
    assert check(SHAPE, {**good, "selection": {"selected_probe_id": "p"}})[0].startswith(
        "$.selection: matches no branch"
    )


def test_fill_adds_what_the_app_always_sends_and_keeps_inventions() -> None:
    filled = fill(SHAPE, {"id": "x", "selection": {}, "made_up": 1})
    assert filled["state"] == "queued" and filled["counts"] == {}
    assert filled["selection"] == {"selected": None}
    assert check(SHAPE, filled) == ["$.made_up: invented (the app never sends it)"]
    assert check(SHAPE, example(SHAPE)) == []


def test_a_response_model_read_from_the_snapshot_sends_every_field() -> None:
    """A concrete OpenAPI schema is read as sent (a field with a default is still always there):
    the rule for a route a contract does not cover (``NOT_COVERED_READS``)."""
    listed = schema_for("miworkbench", "GET", "/api/v1/mcp/approvals", 200)
    assert sorted(listed["required"]) == sorted(listed["properties"])
    assert listed["additionalProperties"] is False
