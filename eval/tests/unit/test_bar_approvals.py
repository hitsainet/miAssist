"""FR-008.14 (F10, E15): the operator's approval lives in the bar, bound to each criterion's value by
its digest. Editing a criterion makes it provisional again; ``confirm`` refuses until all four are
approved."""

from __future__ import annotations

import copy
import hashlib
import json

import pytest

from miassist_eval import bar as barmod
from miassist_eval import cli

SHIPPED = barmod.load(cli.BAR_PATH)
# The approval logic is tested on the shipped bar with its approvals cleared.
BLANK = {**copy.deepcopy(SHIPPED), "approvals": []}
pytestmark = pytest.mark.finding("F10")


def approve_all(bar: dict) -> dict:
    for name in barmod.CRITERIA:
        bar = barmod.approve(bar, name, by="operator", words="as written", on="2026-12-16")
    return bar


def test_the_shipped_bar_carries_the_operators_two_approvals() -> None:
    # FTASKS 9.4: the operator approved success and first_useful_active on 2026-12-16.
    assert barmod.provisional(SHIPPED) == ["calls_reduction", "cells"]
    for name in ("success", "first_useful_active"):
        assert barmod.approved(SHIPPED, name)["approved_by"] == "Sean McIntyre"
    assert barmod.provisional(BLANK) == list(barmod.CRITERIA)
    assert barmod.CRITERIA == ("success", "first_useful_active", "calls_reduction", "cells")


def test_the_digest_is_of_the_loaded_value_in_canonical_json() -> None:
    value = SHIPPED["criteria"]["success"]
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert barmod.criterion_digest(value) == hashlib.sha256(text.encode()).hexdigest()
    # T9: 0.80 and 0.8 are one value once loaded
    assert barmod.criterion_digest({"x": 0.80}) == barmod.criterion_digest({"x": 0.8})


def test_approving_one_criterion_leaves_the_others_provisional() -> None:
    bar = barmod.approve(copy.deepcopy(BLANK), "success", by="op", words="yes", on="2026-12-16")
    assert barmod.approved(bar, "success")["approved_by"] == "op"
    assert barmod.provisional(bar) == ["first_useful_active", "calls_reduction", "cells"]
    assert barmod.check(bar) == bar  # still a valid v2 document


def test_editing_a_criterion_makes_it_provisional_again() -> None:
    bar = approve_all(copy.deepcopy(SHIPPED))
    assert barmod.provisional(bar) == []
    bar["criteria"]["success"]["z"] = 1.96
    assert barmod.provisional(bar) == ["success"]
    bar = approve_all(copy.deepcopy(SHIPPED))
    bar["cells"].pop()
    assert barmod.provisional(bar) == ["cells"]


def test_an_approval_for_another_criterion_with_the_same_value_does_not_count() -> None:
    bar = copy.deepcopy(BLANK)
    bar["approvals"].append(
        {
            "criterion": "first_useful_active",
            "criterion_sha256": barmod.criterion_digest(bar["criteria"]["success"]),
            "approved_by": "op",
            "approved_on": "2026-12-16",
            "words": "w",
        }
    )
    assert "success" in barmod.provisional(bar)


def test_a_confirmed_bar_without_every_approval_is_refused(tmp_path) -> None:
    import yaml

    from miassist_eval import classes

    bar = copy.deepcopy(SHIPPED)
    bar.update(
        status="confirmed",
        confirmed_on="2026-12-16",
        words="ok",
        baseline_report="b",
        baseline_goal_set_sha256="a" * 64,
    )
    path = tmp_path / "bar.yaml"
    path.write_text(yaml.safe_dump(bar))
    with pytest.raises(classes.Refusal) as info:
        barmod.load(path)
    assert info.value.cls == "bar_not_approved"
    path.write_text(yaml.safe_dump(approve_all(bar)))
    assert barmod.load(path)["status"] == "confirmed"
