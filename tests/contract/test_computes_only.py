"""``Route.computes_only``: a POST read that only computes (PADR R2M-4; OVN-miassist-pb003-3).

R1 review fix (OR1-pb-12), 2026-11-16. The flag is the only thing that lets an unmarked POST on
miServer or miDataworks register as a read, so it is never trusted on its own: the registration rules
are pinned here, and the set of flagged routes must equal ``REVIEWED``, a literal list in which each
route cites the app code that shows it writes nothing. A route flagged without review, or a reviewed
route that lost its flag, goes red.
"""

from __future__ import annotations

import dataclasses

import pytest

from miassist.adapters.base import GateClass, ProgrammingError, Route
from miassist.adapters.routes import ROUTES, check_registration
from tests.support.response_shapes import snapshot

#: Every computes-only route, with the app code that shows it computes and writes nothing.
#: 004's three POST reads added at the merge (integration, from the 004/005 fixer's NEEDS.md; each
#: re-read at the snapshot commit: the cited files are unchanged 58087b1..dcec0cb). Re-read at
#: 498efcf2 (the 021-P3 re-vendor, 2026-11-17): operators.py and build_plan_service.py are unchanged
#: since d4c790e7; recipes.py's validate moved one line and versions.py's plan_build six lines, both
#: bodies unchanged. Re-read at f6d6b98c and 06ab2ee30 (the final re-vendor, 2026-11-17): the four
#: cited miDataworks files are unchanged 498efcf2..f6d6b98c; miWorkbench's probe_monitors.py is
#: unchanged above line 1665 (one import line) and the three forecast services are unchanged. Re-read
#: at f70dbe4bb (the 045 follow-up re-pin, 2026-11-24, US Eastern): probe_monitors.py is unchanged
#: above line 1389 (the forecast route's lines 776-813 are byte-identical) and the three forecast
#: services are unchanged 06ab2ee30..f70dbe4bb. Re-read for train A1 (2026-11-25, US Eastern) at
#: miDataworks b10122e4: operators.py and versions.py are unchanged f6d6b98c..b10122e4; recipes.py's
#: validate gains one call, recipe_service.report_generated_heldout (G-c: P43 from the steps, a step
#: warning or error on the result; no db), and build_plan_service.py's plan_build moved to 161-239
#: and reads the inputs' split files: both still write nothing. At miWorkbench 15781e7e9 the forecast
#: route and the three forecast services are unchanged f70dbe4bb..15781e7e9. Re-read for train M-2
#: (006-2, 2026-11-28, US Eastern) at miDataworks 2e172f65: the three routes moved (operators.py
#: validate_params 369-392, recipes.py validate_recipe 146-168, versions.py plan_build 84-104) and
#: two gained reads, recipe_service.report_run_references (MCP gap W3-c: SELECTs the runs and
#: sources a step names, appends step errors or warnings) and, in the plan, bindings.resolve_bindings
#: (reads the bindings as POST /versions resolves them); none adds, flushes or commits a row. At
#: miWorkbench cd4397c7d (006-3) the forecast route moved to 842-882 with a typed 200 (046's
#: ProbeRunForecast) and the same body; probe_run_memory.py changed in three lines (reads only),
#: the time forecast and rule recommendation services are unchanged 15781e7e9..cd4397c7d. Re-read for
#: train M-3 (2026-11-29, US Eastern) at miWorkbench f50707490: probe_monitors.py changed in one
#: decorator (GET /datasets declares its typed 200), so the forecast route moved to 843-883 with the
#: same body; the three forecast services are unchanged cd4397c7d..f50707490. At miDataworks 9b086d94
#: (D-3, train M-3) the three routes' files and the services they call (operators.py, recipes.py,
#: versions.py, recipe_service.py, build_plan_service.py, bindings.py) are unchanged since 2e172f65.
#: Re-read for train M-4 (2026-11-29, US Eastern): at miWorkbench fe0ed9d56 probe_monitors.py and
#: the three forecast services are unchanged f50707490..fe0ed9d56. At miDataworks 992741f7
#: operators.py, versions.py, build_plan_service.py and bindings.py are unchanged 9b086d94..992741f7;
#: recipes.py gains the lower-floor route after line 209 (validate_recipe's 146-168 byte-identical)
#: and recipe_service.py gains the floor helpers, while the five functions validate_recipe calls
#: (resolve_body, preload_rule_sets, validate_body, report_generated_heldout, report_run_references)
#: are unchanged (compared by syntax tree). Re-read for train M-5 (2026-11-30, US Eastern): at
#: miWorkbench 4d0237e1d probe_monitors.py and the three forecast services are unchanged
#: fe0ed9d56..4d0237e1d, and the forecast route is not in the live gate list
#: (``gated_routes``, the snapshot's 74 rows). At miDataworks 4395f902 operators.py, recipes.py, versions.py, recipe_service.py,
#: build_plan_service.py and bindings.py are unchanged 992741f7..4395f902. Re-read for the ENH-015
#: re-pin (2026-12-02): operators.py, recipes.py, versions.py, build_plan_service.py and
#: recipe_service.py are unchanged 4395f902..642316c4, and probe_monitors.py is unchanged
#: 4d0237e1d..d23398446 (``git diff`` empty). Re-read for the ENH-016 re-pin (2026-12-12): probe_monitors.py
#: and the forecast services are unchanged d23398446..26bd051c4, and again 26bd051c4..73a9d0334 for the ENH-016 train 2 re-vendor (2026-12-13) and 73a9d0334..37df469d8 for the 2026-12-14 re-vendor and 37df469d8..3ee406622 for the 053auto re-vendor and 3ee406622..15c74f616 for the SAE-import re-vendor and 15c74f616..98cd0299c for the SAE-rename re-vendor and 98cd0299c..741c4e0e7 for the debt-push re-vendor and 741c4e0e7..1a948ca8d for the fitter-change re-vendor and 1a948ca8d..8e9aca57a for the fit-convergence re-vendor and 8e9aca57a..0eefa21a5 for the 2026-12-17 re-vendor and 0eefa21a5..d59a8921f for the revision-42 re-vendor and d59a8921f..e1d4af082 for the revision-43 re-vendor and e1d4af082..6df4d4a20 for the revision-44 re-vendor and 6df4d4a20..fddbf275d for the 2026-12-18 Hub-profiles re-vendor (``git diff`` empty); fddbf275d..77f2af3bb
#: adds 057's split audit to forecast_probe_run: SELECTs and split_audit_for(raise_on_leak=False), still no db.add,
#: commit or dispatch; probe_monitors.py and the forecast services are unchanged 77f2af3bb..e6791eff2 for the
#: write-scope re-vendor and e6791eff2..a016b7b36 and a016b7b36..88c7cb51d for the 2026-12-19 re-vendors and 88c7cb51d..36e56cef0 for the r55 re-vendor and 36e56cef0..8146e3136 for the r56 re-vendor and 8146e3136..973ce994a for the error-codes r36 re-vendor and 973ce994a..307b425fe for the answers r57 re-vendor and 307b425fe..e9b54f699 for the answers r60 re-vendor and e9b54f699..3b5c30350 for the answers r61 re-vendor (``git diff`` empty); operators.py, recipes.py,
#: versions.py, build_plan_service.py, recipe_service.py and bindings.py are unchanged 642316c4..0cbb70cd. Re-read
#: for the miDataworks 026 re-vendor (2026-12-12): the same six files are unchanged 0cbb70cd..00c057dd (``git diff`` empty). Re-read for the
#: 2026-12-14 re-vendor: 00c057dd..60acd049 changes versions.py (the wsp_role/role query Literals widened to
#: five roles) and recipe_service.report_generated_heldout (any PROTECTED_WSP_ROLES, not only wsp_heldout); both
#: are pure computation, the cited line ranges are unchanged, and no row, job or write was added. Re-read
#: for the 2026-12-17 re-vendor: operators.py, recipes.py, versions.py, build_plan_service.py, recipe_service.py and
#: bindings.py are unchanged 60acd049..71a867aa, and again 71a867aa..ff985579 for the 2026-12-18
#: re-vendor, and ff985579..2d00a40d for the 2026-12-19 re-vendor, and 2d00a40d..6b9d7cf8 for the 2026-12-21 re-vendor, and 6b9d7cf8..c2d68eb7 for the 2026-12-26 re-vendor, and c2d68eb7..0fd0ea0f for the ENH-019 final re-vendor (``git diff`` empty).
REVIEWED: dict[str, str] = {
    "midataworks.validate_operator": (
        "miDataworks 0fd0ea0f (computes-only since 642316c4) "
        "backend/src/api/v1/endpoints/operators.py:369-392 validate_params: "
        "require_allowed + require_valid_params (+ the designer worker's template check) and "
        "returns {valid, ...}; no db session, no job, no write."
    ),
    "midataworks.validate_recipe": (
        "miDataworks 0fd0ea0f (computes-only since 642316c4) "
        "backend/src/api/v1/endpoints/recipes.py:146-168 validate_recipe "
        "(response_model=ValidationOut): validates a recipe body against the operator registry, "
        "and reports P43 from the steps (report_generated_heldout) and each step's missing or "
        "unfinished run (report_run_references, a read); no row, no job."
    ),
    "midataworks.plan_version": (
        "miDataworks 0fd0ea0f (computes-only since 642316c4) "
        "backend/src/api/v1/endpoints/versions.py:84-104 plan_build, docstring "
        "'Writes nothing; never gated'; services/build_plan_service.py:163-249 reads the inputs' "
        "files, the steps' runs and the bindings and returns out['writes'] = 'nothing: no job, no "
        "ledger row, no version'."
    ),
    # Re-read at miWorkbench bdcbc0244 (ENH-019 final re-vendor): the route moved 843-889 -> 943-1000;
    # 069's architecture refusals and 070's barrier concept check are reads raising 422 before
    # anything is tokenised (no db.add, commit or dispatch in the route or barrier_concepts.py).
    "miworkbench.dp_run_forecast": (
        "miWorkbench 307b425fe (re-read at 77f2af3bb: 057 adds a split audit, a read; at bdcbc0244: "
        "069/070 add refusals, reads; moved from 843-889) "
        "backend/src/api/v1/endpoints/probe_monitors.py:943-1000 "
        "forecast_probe_run: 'No GPU, no row, no task'; it SELECTs the model and the view, "
        "runs forecast_for_request / time_forecast_for_request / recommendation_for, and returns; "
        "no db.add, commit or dispatch."
    ),
}

READ_POST = Route(
    id="miworkbench.test_compute",
    app="miworkbench",
    method="POST",
    path="/api/v1/probe-monitors/runs/forecast",
    gate=GateClass.READ,
    purpose="test",
    computes_only=True,
)


def test_the_flagged_routes_are_exactly_the_reviewed_ones() -> None:
    assert {r.id for r in ROUTES if r.computes_only} == set(REVIEWED)


@pytest.mark.parametrize("route_id", sorted(REVIEWED))
def test_a_reviewed_route_is_an_ungated_post_in_the_app(route_id: str) -> None:
    """The app's own route agrees: a POST that carries no approval marker (a gated or conditional
    route is never a computation), at the reviewed commit."""
    route = ROUTES.get(route_id)
    assert route.method == "POST" and route.gate is GateClass.READ
    index = snapshot(route.app)
    op = index["paths"][route.path]["post"]
    assert "x-approval-action" not in op and "x-approval-when" not in op
    assert index["commit"] in REVIEWED[route_id]


def test_computes_only_is_accepted_on_a_post_read() -> None:
    check_registration(READ_POST)


@pytest.mark.parametrize(
    "change",
    [
        {"gate": GateClass.APP_GATED},
        {"gate": GateClass.UNGATED_WRITE, "floor_entry": "detector.create_behaviour"},
        {"method": "GET"},
        {"method": "PUT"},
    ],
    ids=["app_gated", "ungated_write", "get", "put"],
)
def test_computes_only_is_refused_anywhere_but_a_post_read(change: dict[str, object]) -> None:
    with pytest.raises(ProgrammingError, match="computes-only"):
        check_registration(dataclasses.replace(READ_POST, **change))


def test_a_non_get_read_without_a_reason_is_refused() -> None:
    with pytest.raises(ProgrammingError, match="must say why"):
        check_registration(dataclasses.replace(READ_POST, computes_only=False))
