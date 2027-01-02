"""The answer-shape checker reads every rule of a shape (2026-11-25 fix; ENH-013 FR-006.5).

Before this fix ``tests/support/response_shapes.check`` was a hand-written walk over
``properties``, ``items``, ``anyOf``/``oneOf``, ``enum``, ``const`` and ``type``. It followed no
``$ref`` and ignored ``if``/``then``, ``allOf``, ``prefixItems``, bounds and patterns, so an answer
wrong at any of them passed, and every fake built on it could be wrong there. miServer's answer
contract (``docs/schemas/miserver-answers-v1.json`` on miServer's ``feat/044-typed-answers`` at
``a8ff9281``) uses all four, so it would have checked nothing below its first ``$ref``.

Each wrong answer below passed the old walk (``check`` returned ``[]``) and fails now. The first
three are wrong at today's own vendored shapes; the rest are cut down from that contract's
``$defs`` (``ApprovalRead``'s ``if``/``then`` history forms, ``ProbeSummary`` against
``ProbeListItem``). The strict form keeps today's closing and required-ness: an object with
``properties`` is closed unless its ``additionalProperties`` is a schema or ``true``, and
``required`` is the shape's own.
"""

from __future__ import annotations

from typing import Any

import pytest

from tests.support import response_shapes as rs

# -- wrong at today's vendored shapes ---------------------------------------------------------


def test_a_cluster_member_tuple_of_the_wrong_types_is_refused() -> None:
    """``prefixItems``: miServer's ``ClusterSummary.members`` is ``[int, str | null, float]``."""
    shape = rs.schema_for("miserver", "GET", "/api/clusters", 200)
    cluster = rs.at(shape, "data", "clusters", "[]")
    good = rs.fill(cluster, {"members": [[7, "refund", 0.5]]})
    assert rs.check(cluster, good) == []
    wrong = {**good, "members": [["refund", 7, "high"]]}
    assert rs.check(cluster, wrong) == [
        "$.members[0][0]: str where the app sends ['integer']",
        "$.members[0][1]: matches no branch ($.members[0][1]: int where the app sends ['string'])",
        "$.members[0][2]: str where the app sends ['number']",
    ]


def _midataworks_def(name: str) -> Any:
    """One of miDataworks' contract definitions, inlined and strict (as a fake is checked)."""
    from tests.support import answer_contracts as ac

    return ac.strict_form(ac.contract("midataworks").inline({"$ref": f"#/$defs/{name}"}))


def test_a_value_outside_the_apps_pattern_is_refused() -> None:
    """``pattern``: miDataworks' ``ScreenPin.sha256`` (a negatives screen's rule-set pin) is 64 hex.
    Until 006-2 this case was the hand record's ``^apr_`` approval id on ``POST
    /api/v1/detector-sets/send`` (the detector fake sent ``dw_ap_evalfx-1`` for its whole life);
    miDataworks' contract typed that id as a plain string, so the case moved to a pattern the
    contract declares. Since revision 4 (train CL) it types the id ``^apr_[0-9a-f]{24}$`` again, and
    the fakes mint their ids from that pattern (``shapes.approval_id``, train M-4)."""
    pin = _midataworks_def("ScreenPin")
    good = {"name": "pii-main", "sha256": "0" * 64, "version": 1}
    assert rs.check(pin, good) == []
    found = rs.check(pin, {**good, "sha256": "sha256:" + "0" * 64})
    assert len(found) == 1 and found[0].startswith("$.sha256: ") and "does not match" in found[0]


def test_a_list_below_its_minimum_is_refused() -> None:
    """``minItems``: miDataworks' ``OpenAIScoringTemplate.label_set`` holds at least two labels.
    Until 006-2 this case was the hand record's thirteen-step behaviour journey, which miDataworks'
    contract does not bound."""
    labels = rs.at(_midataworks_def("OpenAIScoringTemplate"), "label_set")
    assert labels["minItems"] == 2
    assert rs.check(labels, ["yes", "no"]) == []
    (found,) = rs.check(labels, ["yes"])
    assert found.startswith("$: [") and found.endswith("is too short") and len(found) < 200


# -- the contract's forms: $ref, if/then, allOf -------------------------------------------------

SUMMARY: dict[str, Any] = {
    "properties": {"id": {"type": "string"}, "derived_from": {"type": ["string", "null"]}},
    "required": ["id", "derived_from"],
    "type": "object",
}
CONTRACT: dict[str, Any] = {
    "$defs": {
        "ProbeSummary": SUMMARY,
        "ProbeListItem": {
            "properties": {**SUMMARY["properties"], "results_total": {"type": "integer"}},
            "required": [*SUMMARY["required"], "results_total"],
            "type": "object",
        },
        "ProbeCapacity__history": {
            "properties": {"armed": {"type": "integer"}, "cards": {"type": "array"}},
            "type": "object",
        },
        "ApprovalRead": {
            "properties": {
                "approval_id": {"type": "string"},
                "action": {"type": "string"},
                "summary": {"additionalProperties": True, "type": "object"},
                "result": {},
            },
            "required": ["action", "summary", "result"],
            "type": "object",
            "allOf": [
                {
                    "if": {
                        "properties": {"action": {"const": "capacity_measure"}},
                        "required": ["action"],
                    },
                    "then": {
                        "properties": {
                            "result": {
                                "anyOf": [
                                    {"$ref": "#/$defs/ProbeCapacity__history"},
                                    {"type": "null"},
                                ]
                            }
                        }
                    },
                },
                {"required": ["approval_id"]},
            ],
        },
    },
    "responses": {
        "POST /api/probes/import": {"201": {"$ref": "#/$defs/ProbeSummary"}},
        "GET /api/probes": {"200": {"items": {"$ref": "#/$defs/ProbeListItem"}, "type": "array"}},
        "GET /api/approvals/{approval_id}": {"200": {"$ref": "#/$defs/ApprovalRead"}},
    },
}


def answer(route: str, status: str = "200") -> Any:
    """The answer schema of ``route``: a part of ``CONTRACT``, checked with the whole as root."""
    return CONTRACT["responses"][route][status]


def test_a_summary_carrying_a_list_field_is_invented_through_its_ref() -> None:
    """FR-006.5's first case: ``results_total`` belongs only to ``ProbeListItem``."""
    part = answer("POST /api/probes/import", "201")
    good = {"id": "p1", "derived_from": None}
    assert rs.check(part, good, root=CONTRACT) == []
    assert rs.check(part, {**good, "results_total": 3}, root=CONTRACT) == [
        "$.results_total: invented (the app never sends it)"
    ]


def test_a_list_item_without_its_list_field_is_dropped_through_its_ref() -> None:
    part = answer("GET /api/probes")
    item = {"id": "p1", "derived_from": None}
    assert rs.check(part, [{**item, "results_total": 3}], root=CONTRACT) == []
    assert rs.check(part, [item], root=CONTRACT) == [
        "$[0].results_total: dropped (the app always sends it)"
    ]


APPROVAL = {"approval_id": "apr_1", "action": "capacity_measure", "summary": {}, "result": None}


def test_an_approval_result_is_checked_in_the_form_its_action_names() -> None:
    """``if``/``then``: a ``capacity_measure`` approval's ``result`` is a capacity."""
    part = answer("GET /api/approvals/{approval_id}")
    good = {**APPROVAL, "result": {"armed": 2, "cards": []}}
    assert rs.check(part, good, root=CONTRACT) == []
    assert rs.check(part, {**good, "result": {"armed": "two"}}, root=CONTRACT) == [
        "$.result: matches no branch ($.result.armed: str where the app sends ['integer'])"
    ]
    assert rs.check(part, {**good, "result": {"made_up": 1}}, root=CONTRACT)[0].startswith(
        "$.result: matches no branch ($.result.made_up: invented"
    )
    # another action leaves ``result`` as the base model says (unconstrained here)
    assert rs.check(part, {**good, "action": "model_load", "result": {"x": 1}}, root=CONTRACT) == []


def test_the_partial_subschemas_are_not_closed() -> None:
    """An ``if`` names only ``action`` and a ``then`` only ``result``: closing either would refuse
    every real approval (the ``if`` would never match, so its ``then`` would never apply)."""
    part = answer("GET /api/approvals/{approval_id}")
    assert rs.check(part, APPROVAL, root=CONTRACT) == []
    assert rs.check(part, {**APPROVAL, "result": {"armed": "x"}}, root=CONTRACT) != []


def test_an_all_of_rule_is_read() -> None:
    part = answer("GET /api/approvals/{approval_id}")
    missing = {k: v for k, v in APPROVAL.items() if k != "approval_id"}
    assert rs.check(part, missing, root=CONTRACT) == [
        "$.approval_id: dropped (the app always sends it)"
    ]


def test_a_new_key_in_an_open_map_passes() -> None:
    """FR-006.5: an object whose ``additionalProperties`` is a schema or ``true`` stays open."""
    part = answer("GET /api/approvals/{approval_id}")
    assert rs.check(part, {**APPROVAL, "summary": {"anything": 1}}, root=CONTRACT) == []


def test_a_ref_that_does_not_resolve_is_reported_not_passed() -> None:
    found = rs.check({"$ref": "#/$defs/Missing"}, {"x": 1})
    assert len(found) == 1 and "does not resolve" in found[0]


def test_an_external_document_resolves_through_resources() -> None:
    uri = "https://example.invalid/schemas/thing-v1.json"
    shape = {"properties": {"thing": {"$ref": uri}}, "required": ["thing"]}
    thing = {"properties": {"n": {"type": "integer"}}, "required": ["n"]}
    assert rs.check(shape, {"thing": {"n": 1}}, resources={uri: thing}) == []
    assert rs.check(shape, {"thing": {"n": 1, "m": 2}}, resources={uri: thing}) == [
        "$.thing.m: invented (the app never sends it)"
    ]


# -- today's semantics, kept --------------------------------------------------------------------


def test_an_object_with_properties_is_closed_without_saying_so() -> None:
    """A hand-derived entry rarely writes ``additionalProperties``; it has always been closed."""
    shape = {"properties": {"a": {"type": "string"}}, "required": ["a"]}
    assert rs.check(shape, {"a": "x", "b": 1}) == ["$.b: invented (the app never sends it)"]
    assert rs.check({"type": "object"}, {"b": 1}) == []


def test_required_is_never_widened() -> None:
    """FR-006.5: a field the shape leaves out of ``required`` may be absent."""
    shape = {"properties": {"a": {"type": "string"}, "b": {"type": "string"}}, "required": ["a"]}
    assert rs.check(shape, {"a": "x"}) == []


def test_an_object_that_says_it_is_open_stays_open() -> None:
    """An object with ``properties`` AND ``additionalProperties: true`` (three in miServer's
    contract) or a schema keeps what it says; only an unsaid one is closed."""
    named = {"a": {"type": "string"}}
    assert rs.check({"properties": named, "additionalProperties": True}, {"a": "x", "b": 1}) == []
    typed = {"properties": named, "additionalProperties": {"type": "integer"}}
    assert rs.check(typed, {"a": "x", "b": 1}) == []
    assert rs.check(typed, {"a": "x", "b": "y"}) == ["$.b: str where the app sends ['integer']"]


def test_a_map_checks_its_values() -> None:
    shape = {"type": "object", "additionalProperties": {"type": "integer"}}
    assert rs.check(shape, {"x": 1, "y": "2"}) == ["$.y: str where the app sends ['integer']"]


@pytest.mark.parametrize("value", [1.0, True])
def test_an_integer_is_an_int(value: Any) -> None:
    assert rs.check({"type": "integer"}, value) == [
        f"$: {type(value).__name__} where the app sends ['integer']"
    ]


def test_one_of_matching_two_branches_is_refused() -> None:
    shape = {"oneOf": [{"type": "integer"}, {"type": "number"}]}
    assert rs.check(shape, 1.5) == []
    assert rs.check(shape, 1) == ["$: matches more than one branch (the app sends one)"]


def test_one_of_branches_that_read_the_same_are_one_shape() -> None:
    """Two external documents read as open objects (AT3) cannot be told apart here: a value
    matching both is the app's one answer, and a value matching neither is still refused
    (miWorkbench's probe definition, ``oneOf`` [v1, v2] since revision 72)."""
    shape = {"oneOf": [{"type": "object"}, {"type": "object"}]}
    assert rs.check(shape, {"kind": "probe"}) == []
    assert rs.check(shape, "x") != []
    from tests.support import answer_contracts as ac

    route = "/api/v1/probe-monitors/probes/{probe_id}/definition"
    found = ac.resolved("miworkbench", "GET", route, 200)
    assert rs.check(found, {"schema_version": 2, "head": {}}) == []
    assert rs.check(found, []) != []


def test_a_wrong_type_is_the_only_report_at_its_place() -> None:
    """As before: a value of the wrong type is not also reported against the type's bounds."""
    shape = {"properties": {"n": {"type": "string", "enum": ["a"], "minLength": 3}}}
    assert rs.check(shape, {"n": 5}) == ["$.n: 5 is not one of ['a']"]


def _approval_id_fields(app: str) -> list[Any]:
    """Every field of ``app``'s contract its ``APPROVAL_ID_PATTERN`` types, as the fakes are checked."""
    from tests.support import answer_contracts as ac

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            if str(node.get("x-code-set", "")).endswith("APPROVAL_ID_PATTERN"):
                yield node
            for value in node.values():
                yield from walk(value)
        elif isinstance(node, list):
            for value in node:
                yield from walk(value)

    return [ac.strict_form(f) for f in walk(ac.contract(app).doc.get("$defs") or {})]


@pytest.mark.parametrize("app", ["miserver", "midataworks", "miforge"])
def test_a_minted_approval_id_is_one_every_id_field_admits(app: str) -> None:
    """``shapes.approval_id`` mints, for any ``n``, an id each of the app's approval-id fields
    admits, hex letters and the widest value included, and distinct ids for distinct ``n``.

    The fakes' counters never pass 9, so they only ever mint decimal digits: upper-case hex
    survived every fake-backed test (control S5, train M-4 review, 2026-11-30 ET). The width itself
    is the producer's and is not restated here: miAssist's ``src/`` passes approval ids through
    unread, and the copy that states the width is pinned byte for byte to its producer."""
    from tests.support import shapes

    fields = _approval_id_fields(app)
    assert fields, f"{app}'s contract types no approval id: the check would pass vacuously"
    widest = 16 ** shapes.approval_id_digits(app) - 1
    minted = [shapes.approval_id(app, n) for n in (1, 10, 0xABCDEF, widest)]
    assert len(set(minted)) == len(minted)
    for value in minted:
        for field in fields:
            assert rs.check(field, value) == [], (app, value, field)
    assert any(rs.check(f, minted[0].upper()) for f in fields), "the pattern admits upper case"
