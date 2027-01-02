"""Each app's answer source, held to its files (ENH-013 006; FR-006.1 to FR-006.3, FR-006.6).

- **The state (FR-006.3, MA4).** ``answer_contracts.ANSWER_SOURCES`` names each of the four apps
  ``vendored`` (since 006-4 the only state). Each has its contract in ``docs/schemas/`` (kind and
  digest checked), an ownership entry and a README row; the hand records are gone
  (``tests/contract/test_hand_records.py``). M5 (an app without its copy) turns this red.
- **The pins (FR-006.2).** A ``vendored`` app's OpenAPI snapshot is pinned at the commit its README
  row says the contract was copied at.
- **The external documents (AT3).** Each contract's ``external`` ``$id``s are listed here, so a new
  one is a reviewed change; each is read as an open object.
- **The registry walk (FR-006.6).** Every registered route (``miassist.adapters.routes.ROUTES``,
  the live registry, never source text) reads its success shapes from the source its app's state
  names: ``contract``, or ``snapshot`` for a route its contract does not cover
  (``NOT_COVERED_READS``). The walk counts every registered route (M11 drops one from it).
  The status each fake answers is checked against the same lookup at every playbook test's teardown
  (``shapes.ShapedFakeApp``), so a fake status the contract lacks fails there.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from miassist.adapters.routes import ROUTES
from tests.contract.schema_ownership import OWNERSHIP, Vendored
from tests.support import answer_contracts as ac
from tests.support import response_shapes as rs
from tests.support import shapes

ROOT = Path(__file__).resolve().parents[2]
README = ROOT / "docs" / "schemas" / "README.md"

#: The state each push leaves (006-1 flips miServer, 006-2 miDataworks, 006-3 miWorkbench, 006-4
#: miForge). A change to ``ANSWER_SOURCES`` changes this line too, in the same reviewed commit.
STATE_AT_THIS_PUSH = {
    "miserver": "vendored",
    "midataworks": "vendored",
    "miworkbench": "vendored",
    "miforge": "vendored",
}
#: Each vendored contract's ``external`` ``$id``s (AT3), filled as each is vendored.
EXTERNAL_IDS: dict[str, tuple[str, ...]] = {
    "miforge": (
        "https://hitsai.net/schemas/adapter-manifest-v1.json",
        "https://hitsai.net/schemas/batch-record-v1.json",
        "https://hitsai.net/schemas/checkpoint-manifest-v1.json",
        "https://hitsai.net/schemas/miforge-wsp-bundle-v1.json",
        "https://hitsai.net/schemas/miforge-wsp-patch-v1.json",
        "https://hitsai.net/schemas/miforge-wsp-run-v1.json",
        "https://hitsai.net/schemas/pack-definition-v1.json",
        "https://hitsai.net/schemas/step-record-v1.json",
    ),
    "miworkbench": (
        "https://hitsai.net/schemas/jlens-artifact-v2.json",
        "https://hitsai.net/schemas/mistudio/behaviour-verdict-v1.json",
        "https://raw.githubusercontent.com/hitsainet/miStudio/main/docs/schemas/circuit-definition-v1.json",
        "https://raw.githubusercontent.com/hitsainet/miStudio/main/docs/schemas/cluster-definition-v1.json",
        "https://raw.githubusercontent.com/hitsainet/miStudio/main/docs/schemas/jspace-contracts-v1.json",
        "https://raw.githubusercontent.com/hitsainet/miStudio/main/docs/schemas/probe-definition-v1.json",
        "https://raw.githubusercontent.com/hitsainet/miWorkbench/main/docs/schemas/probe-definition-v2.json",
    ),
    "midataworks": (
        "https://raw.githubusercontent.com/hitsainet/miDataworks/main/docs/schemas/midataworks-dataset-version-v1.json",
        "https://raw.githubusercontent.com/hitsainet/miDataworks/main/docs/schemas/midataworks-rubric-v1.json",
        "https://raw.githubusercontent.com/hitsainet/miDataworks/main/docs/schemas/midataworks-rule-set-v1.json",
        "https://raw.githubusercontent.com/hitsainet/miDataworks/main/docs/schemas/midataworks-runner-v1.json",
    ),
    "miserver": (
        "https://hitsai.net/schemas/circuit-definition-v2.json",
        "https://hitsai.net/schemas/cluster-definition-v2.json",
        "https://hitsai.net/schemas/mistudio/behaviour-verdict-v1.json",
        "https://raw.githubusercontent.com/hitsainet/miDataworks/main/docs/schemas/midataworks-rule-set-v1.json",
        "https://raw.githubusercontent.com/hitsainet/miStudio/main/docs/schemas/circuit-definition-v1.json",
        "https://raw.githubusercontent.com/hitsainet/miStudio/main/docs/schemas/cluster-definition-v1.json",
    ),
}


def test_the_state_table() -> None:
    assert tuple(ac.ANSWER_SOURCES) == ac.APPS
    assert set(ac.ANSWER_SOURCES.values()) <= {"hand", "vendored"}
    assert ac.ANSWER_SOURCES == STATE_AT_THIS_PUSH


@pytest.mark.parametrize("app", ac.APPS)
def test_a_state_is_held_to_its_files(app: str) -> None:
    assert ac.vendored(app)
    assert ac.path(app).is_file(), f"{app} is vendored but {ac.path(app)} is missing"
    assert ac.contract(app).doc == ac.load(app)
    assert isinstance(OWNERSHIP.get(ac.FILES[app]), Vendored), f"{ac.FILES[app]} has no entry"


def test_a_copy_row_is_read() -> None:
    """The row reader the pin tests use."""
    row = (
        "| `miserver-answers-v1.json` | vendored | miServer | copied at a8ff9281, revision 1; 182 |"
    )
    assert ac.copied(row) == ("a8ff9281", 1)
    with pytest.raises(ac.ContractError, match="does not say"):
        ac.copied("| `x.json` | vendored | miServer | copied from a branch |")


@pytest.mark.parametrize("app", [a for a in ac.APPS if ac.vendored(a)])
def test_a_vendored_snapshot_is_pinned_at_its_contract_commit(app: str) -> None:
    """FR-006.2 AC: the snapshot and the copy come from ONE producer commit (M3 moves one)."""
    commit, revision = ac.copied(ac.readme_row(ac.FILES[app]))
    assert str(rs.snapshot(app)["commit"]) == commit
    assert ac.contract(app).doc.get("revision") == revision


@pytest.mark.parametrize("app", ac.APPS)
def test_each_route_index_is_taken_with_its_snapshot(app: str) -> None:
    """``scripts/snapshot_openapi.py`` writes an app's snapshot and its full route index in one run
    from one commit. Train M-5's control SN2 moved the index's commit alone and no test noticed; the
    never-routes and the gate markers are read from the index, so it must be the snapshot's."""
    index = json.loads((rs.OPENAPI / f"{app}.index.json").read_text())
    snapshot = rs.snapshot(app)
    assert (index["commit"], index["ref"]) == (snapshot["commit"], snapshot["ref"]), app


def test_each_vendored_contract_lists_its_external_documents() -> None:
    vendored = [a for a in ac.APPS if ac.vendored(a)]
    assert sorted(EXTERNAL_IDS) == sorted(vendored)
    for app in vendored:
        contract = ac.contract(app)
        assert tuple(sorted(contract.external)) == EXTERNAL_IDS[app]
        for uri in contract.external:
            assert contract.inline({"$ref": uri}) == {"type": "object"}


# -- the registry walk (FR-006.6) ----------------------------------------------------------------


def success_statuses(route: Any) -> list[str]:
    op = rs.snapshot(route.app).get("paths", {}).get(route.path, {}).get(route.method.lower(), {})
    return sorted(s for s in op.get("responses", {}) if s.startswith("2"))


def walk(routes: Any) -> list[tuple[str, str, str, str]]:
    """``(route id, status, source, problem)`` for each registered route's success statuses."""
    seen: list[tuple[str, str, str, str]] = []
    for route in routes:
        statuses = success_statuses(route)
        if ac.vendored(route.app) and not statuses:
            seen.append((route.id, "", "", "no success status to read"))
        for status in statuses or [""]:
            if not status:
                seen.append((route.id, "", "", ""))
                continue
            source = rs.shape_source(route.app, route.method, route.path, status)
            want = {"contract"}
            if f"{route.method} {route.path}" in ac.NOT_COVERED_READS.get(route.app, {}):
                want = {"snapshot"}  # the contract does not cover it (006-3)
            problem = "" if source in want else f"{source} for a {ac.ANSWER_SOURCES[route.app]} app"
            if (
                ac.vendored(route.app)
                and rs.schema_for(route.app, route.method, route.path, status) is None
            ):
                problem = problem or "the contract has no such answer"
            seen.append((route.id, status, source, problem))
    return seen


def test_every_registered_route_reads_its_apps_source() -> None:
    walked = walk(ROUTES)
    problems = [w for w in walked if w[3]]
    assert not problems, problems
    assert len({w[0] for w in walked}) == len(ROUTES) == len({r.id for r in ROUTES})
    vendored = [r for r in ROUTES if ac.vendored(r.app)]
    uncovered = [
        r for r in vendored if f"{r.method} {r.path}" in ac.NOT_COVERED_READS.get(r.app, {})
    ]
    assert len(uncovered) == sum(len(v) for v in ac.NOT_COVERED_READS.values())
    assert {w[0] for w in walked if w[2] == "snapshot" and w[0] in {r.id for r in vendored}} == {
        r.id for r in uncovered
    }
    assert len({w[0] for w in walked if w[2] == "contract"}) == len(vendored) - len(uncovered)


def test_the_walk_counts_what_it_reads() -> None:
    """96 routes on 2026-11-25 (BRD §1); a smaller registry is a change to review, not a pass."""
    assert len(ROUTES) >= 96
    by_app = {app: sum(1 for r in ROUTES if r.app == app) for app in ac.APPS}
    assert by_app == {"miserver": 16, "midataworks": 37, "miworkbench": 37, "miforge": 6}, by_app


# -- the FPRD's cases on miServer's real contract (006-1; FR-006.4, FR-006.5) ----------------------


def _data(shape: Any) -> Any:
    return next(b for b in shape["properties"]["data"]["anyOf"] if b.get("type") != "null")


def test_miservers_status_answer_reads_whole() -> None:
    """FR-006.4 AC: ``GET /api/probes/status`` is ``ApiResponse[ProbeStatus]`` with every reference
    resolved; an ``excluded`` route has no shape."""
    assert ac.vendored("miserver")
    shape = rs.schema_for("miserver", "GET", "/api/probes/status", 200)
    assert (
        shape is not None
        and shape["title"] == "ApiResponse[ProbeStatus]"
        and "$ref" not in str(shape)
    )
    assert rs.schema_for("miserver", "GET", "/api/health/metrics/prometheus", 200) is None


def test_miservers_strict_form_holds_fakes_to_the_real_shapes() -> None:
    """FR-006.5 ACs on the real contract: ``results_total`` is invented in an import's
    ``ProbeSummary`` and dropped from a list's ``ProbeListItem``; a chat completion may omit
    ``system_fingerprint``; an approval's ``summary`` map takes a new key."""
    imported = _data(rs.schema_for("miserver", "POST", "/api/probes/import", 200))
    summary = shapes.fill(imported, id="evalfx-p", name="p")
    assert rs.check(imported, {**summary, "results_total": 1}) == [
        "$.results_total: invented (the app never sends it)"
    ]
    item = _data(rs.schema_for("miserver", "GET", "/api/probes", 200))["items"]
    row = shapes.fill(item, id="evalfx-p", name="p")
    assert rs.check(item, {k: v for k, v in row.items() if k != "results_total"}) == [
        "$.results_total: dropped (the app always sends it)"
    ]
    chat = rs.schema_for("miserver", "POST", "/v1/chat/completions", 200)
    answer = shapes.fill(chat)
    assert "system_fingerprint" not in answer and rs.check(chat, answer) == []
    approval = _data(rs.schema_for("miserver", "GET", "/api/approvals/{approval_id}", 200))
    assert approval["properties"]["summary"]["additionalProperties"] is True


# -- an excluded JSON attachment miAssist reads (006-2) ------------------------------------------


MANIFEST = ("GET", "/api/v1/versions/{version_id}/manifest")


def test_an_attachment_is_held_to_the_fields_miassist_reads() -> None:
    """miDataworks' contract excludes the version manifest (stored bytes, untyped); its shape here
    is only what the lineage screen reads: ``sources`` items with a ``source_id``, and ``inputs``.
    """
    assert ac.contract("midataworks").entry(*MANIFEST, 200) is None
    assert rs.shape_source("midataworks", *MANIFEST, 200) == "contract"
    shape = rs.schema_for("midataworks", *MANIFEST, 200)
    good = {"format": "dw.version-manifest/v1", "sources": [{"source_id": "s", "kind": "hf"}]}
    assert rs.check(shape, {**good, "inputs": []}) == []
    assert rs.check(shape, good) == ["$.inputs: dropped (the app always sends it)"]
    assert rs.check(shape, {**good, "inputs": [], "sources": [{"kind": "hf"}]}) == [
        "$.sources[0].source_id: dropped (the app always sends it)"
    ]
    assert ac.attachment_shape("midataworks", *MANIFEST, 404) is None


def test_an_attachment_read_the_contract_types_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """An ``ATTACHMENT_READS`` entry is only for a route the contract excludes as JSON: once the
    producer types it (or drops it), the entry must go."""
    typed = "GET /api/v1/versions/{version_id}/lineage"
    monkeypatch.setitem(ac.ATTACHMENT_READS, "midataworks", {typed: {"inputs": ()}})
    with pytest.raises(ac.ContractError, match="does not exclude it as a JSON attachment"):
        ac.attachment_shape("midataworks", "GET", typed.split(" ", 1)[1], 200)


# -- a route the contract does not cover (006-3) --------------------------------------------------


#: miAssist's two miWorkbench reads that revision 1 listed as ``not_covered`` (train M-2) and
#: revision 3 covers (W-3, f50707490; train M-3), each with the definition its 200 answer names.
COVERED_AT_REVISION_3 = {
    "GET /api/v1/mcp/approvals": "ApprovalListResponse",
    "GET /api/v1/probe-monitors/datasets": "ProbeDatasetAnswer",
}


def test_miassists_two_workbench_reads_are_read_from_the_contract() -> None:
    """Revision 3 of miWorkbench's contract covers the two reads revision 1 did not; their shape is
    the contract's, not the snapshot's, and a fake is held to it (train M-3; controls W3-N1/N2)."""
    assert ac.NOT_COVERED_READS.get("miworkbench", {}) == {}
    doc = ac.contract("miworkbench").doc
    assert doc["revision"] >= 3
    for route, definition in COVERED_AT_REVISION_3.items():
        method, template = route.split(" ", 1)
        assert route not in doc["not_covered"]
        assert definition in json.dumps(doc["responses"][route]["200"])
        assert ac.contract("miworkbench").entry(method, template, 200) is not None
        assert rs.shape_source("miworkbench", method, template, 200) == "contract"
        assert rs.schema_for("miworkbench", method, template, 200) is not None
    listed = rs.schema_for("miworkbench", "GET", "/api/v1/mcp/approvals", 200)
    assert rs.check(listed, {**rs.example(listed), "invented": 1}) == [
        "$.invented: invented (the app never sends it)"
    ]
    views = rs.schema_for("miworkbench", "GET", "/api/v1/probe-monitors/datasets", 200)
    assert views["type"] == "array"
    assert rs.check(views, [{**rs.example(views["items"]), "invented": 1}]) == [
        "$[0].invented: invented (the app never sends it)"
    ]


def test_an_uncovered_read_is_the_snapshots_model_at_the_contracts_commit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The rule M-3 kept for the next uncovered read still reads the snapshot (train M-3 review,
    2026-11-29). With ``NOT_COVERED_READS`` empty nothing exercised it: answering ``contract``
    with no shape (M3-LK1), or no shape at all (M3-LK2), survived the whole suite. Here revision
    1's state is restored in memory: the approval list is ``not_covered`` and has no answer, so its
    shape is the snapshot's ``ApprovalListResponse``, as SENT, and a fake is held to it."""
    route = "GET /api/v1/mcp/approvals"
    method, template = route.split(" ", 1)
    doc = json.loads(json.dumps(ac.contract("miworkbench").doc))
    doc["responses"].pop(route)
    doc["not_covered"] = {**doc["not_covered"], route: "revision 1 (train M-2)"}
    monkeypatch.setitem(ac.LOADED, "miworkbench", ac.Contract("miworkbench", doc))
    monkeypatch.setitem(ac.NOT_COVERED_READS, "miworkbench", {route: "the pending cap"})
    assert ac.contract("miworkbench").entry(method, template, 200) is None
    assert rs.shape_source("miworkbench", method, template, 200) == "snapshot"
    shape = rs.schema_for("miworkbench", method, template, 200)
    sent = rs.openapi_schema("miworkbench", method, template, 200)
    assert sent is not None and shape == ac.strict_form(rs.all_required(sent))
    assert rs.check(shape, rs.example(shape)) == []
    assert rs.check(shape, {**rs.example(shape), "invented": 1}) == [
        "$.invented: invented (the app never sends it)"
    ]


def test_an_uncovered_read_the_contract_covers_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    covered = "GET /api/v1/mcp/approvals/{request_id}"
    monkeypatch.setitem(ac.NOT_COVERED_READS, "miworkbench", {covered: "x"})
    with pytest.raises(ac.ContractError, match="does not list it as not covered"):
        ac.not_covered_shape("miworkbench", "GET", covered.split(" ", 1)[1], 200)


# -- miForge's references into its published documents (006-4) ------------------------------------


VALIDATE = ("POST", "/api/v1/wsp/runs/validate", 200)


def test_a_part_of_an_external_document_is_any_value_in_both_forms() -> None:
    """miForge's contract names parts of its published documents (``WspRunValidation.budgets`` is
    ``miforge-wsp-run-v1.json#/$defs/Budgets``; ``WspRunSnapshot``'s fields are its
    ``#/properties/...``). miAssist vendors none of them (AT3): a part is any value, through the
    inlined form a fake is checked by and through the ``$ref`` form ``answer_contracts.check``
    resolves in its registry (controls F-R1, F-R2)."""
    shape = rs.schema_for("miforge", *VALIDATE)
    assert "type" not in shape["properties"]["budgets"]
    for budgets in ({"forward_passes": 4}, "a string", [1], None):
        value = rs.fill(shape, {"budgets": budgets})
        assert rs.check(shape, value) == [], budgets
        assert ac.check("miforge", *VALIDATE, value) == [], budgets
    assert ac.check("miforge", *VALIDATE, {**rs.fill(shape, {}), "invented": 1}) != []


def test_a_miforge_refusal_carries_details() -> None:
    """miForge's one error shape always carries ``details`` (``ErrorBody``); the fakes' refusal is
    held to it (control F-F1)."""
    import json

    from tests.support.fake_apps import FakeApp

    body = json.loads(FakeApp("miforge").error(404, "run_not_found").content)
    assert shapes.violations("miforge", "GET /api/v1/wsp/runs", 404, body) == []
    assert shapes.violations("miforge", "GET /api/v1/wsp/runs", 404, {"error": {"code": "x"}})


def test_the_row_keys_test_names_every_wsp_row_list() -> None:
    """``tests/cross_repo/test_miforge_row_keys_live.py`` holds each WSP list whose rows are a
    ``Wsp…Row`` model in the copy (FR-020.26's two lists), under its rows' key. Its table is kept
    by hand, so a list dropped from it was checked by nothing (control K-5, train M-4 review,
    2026-11-30 ET)."""
    from tests.cross_repo.test_miforge_row_keys_live import LISTS

    doc = ac.contract("miforge").doc
    defs = doc["$defs"]
    found = {}
    for route, answers in doc["responses"].items():
        if not route.startswith("GET /api/v1/wsp/"):
            continue
        answer = defs.get(str((answers.get("200") or {}).get("$ref", "")).rsplit("/", 1)[-1], {})
        for name, node in (answer.get("properties") or {}).items():
            row = str((node.get("items") or {}).get("$ref", "")).rsplit("/", 1)[-1]
            if node.get("type") == "array" and row.startswith("Wsp") and row.endswith("Row"):
                found[route] = name
    assert found and found == LISTS
