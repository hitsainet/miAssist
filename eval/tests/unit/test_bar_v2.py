"""FR-008.13 and FR-008.22 (F10): bar v2, the Wilson rule over the first n runs, v1 read only to
label, a malformed bar refused, and ``report`` validating the bar before use."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
import yaml

from miassist_eval import bar as barmod
from miassist_eval import classes, cli, report
from tests.support.records import runs

SHIPPED = barmod.load(cli.BAR_PATH)
pytestmark = pytest.mark.finding("F10")


def test_the_shipped_bar_is_v2_at_e15s_values_and_provisional() -> None:
    assert SHIPPED["schema"] == "miassist.eval-bar/v2"
    assert SHIPPED["status"] == "provisional"
    assert [a["criterion"] for a in SHIPPED["approvals"]] == ["success", "first_useful_active"]
    for name in ("success", "first_useful_active"):
        c = SHIPPED["criteria"][name]
        assert (c["rule"], c["n"], c["z"], c["lower_bound"]) == (
            "wilson_lower_bound",
            30,
            1.645,
            0.75,
        )
    assert SHIPPED["criteria"]["first_useful_active"]["seconds"] == 600
    assert SHIPPED["criteria"]["calls_reduction"] == {"min": 0.5, "median_over": "successes"}


def test_the_bound_is_unrounded_and_known() -> None:
    assert report.wilson_lower(28, 30, 1.645) == pytest.approx(0.8172707302, abs=1e-9)
    assert report.wilson_lower(27, 30, 1.645) == pytest.approx(0.7744836078, abs=1e-9)
    assert report.wilson_lower(26, 30, 1.645) == pytest.approx(0.7339519, abs=1e-6)
    assert round(report.wilson_lower(27, 30, 1.645), 4) == 0.7745


def test_27_of_30_passes_and_26_does_not() -> None:
    assert report.verdicts(runs(30, failures=3), SHIPPED, 40)["success"] == "PASS"
    assert report.verdicts(runs(30, failures=4), SHIPPED, 40)["success"] == "FAIL"


def test_29_valid_runs_read_not_measured() -> None:
    assert report.verdicts(runs(29), SHIPPED, 40)["success"] == "NOT MEASURED"


def test_time_at_exactly_600_seconds_is_not_fast() -> None:
    slow = runs(26) + runs(4, 26, first_useful=600.0)
    assert report.verdicts(slow, SHIPPED, 40)["time"] == "FAIL"  # 26 fast of 30
    ok = runs(27) + runs(3, 27, first_useful=600.0)
    assert report.verdicts(ok, SHIPPED, 40)["time"] == "PASS"  # 27 fast of 30


def test_a_v1_bar_loads_but_is_never_judged(tmp_path: Path) -> None:
    v1 = {
        "schema": "miassist.eval-bar/v1",
        "status": "provisional",
        "criteria": {
            "success": {"k": 9, "of": 10},
            "calls_reduction": {"min": 0.5},
            "first_useful_active": {"seconds": 600, "k": 9, "of": 10},
        },
        "cells": [{"playbook": "detector-probe", "client": "claude_code", "tier": "1b"}],
        "confirmed_on": None,
        "words": None,
        "baseline_report": None,
        "baseline_goal_set_sha256": None,
    }
    path = tmp_path / "bar.yaml"
    path.write_text(yaml.safe_dump(v1))
    loaded = barmod.load(path)
    assert loaded["schema"] == "miassist.eval-bar/v1"
    with pytest.raises(classes.Refusal) as info:
        report.summarise("t", runs(10), [], loaded, True, {}, ["s"])
    assert info.value.cls == "bar_v1_not_judged"


@pytest.mark.parametrize(
    "breakage",
    [
        lambda b: b["criteria"]["success"].pop("n"),
        lambda b: b["criteria"]["success"].update(lower_bound=1.2),
        lambda b: b["criteria"]["success"].update(rule="count"),
        lambda b: b.update(extra=1),
        lambda b: b.update(schema="miassist.eval-bar/v9"),
        lambda b: b["approvals"].append({"criterion": "success"}),
    ],
)
def test_a_malformed_bar_is_refused(tmp_path: Path, breakage) -> None:
    doc = copy.deepcopy(SHIPPED)
    breakage(doc)
    path = tmp_path / "bar.yaml"
    path.write_text(yaml.safe_dump(doc))
    with pytest.raises(classes.Refusal) as info:
        barmod.load(path)
    assert info.value.cls == "bar_invalid"


def test_report_validates_the_bar_before_use(tmp_path: Path, monkeypatch, capsys) -> None:
    """Latent defect (FR-008.22): ``cmd_report`` used to read the bar with ``yaml.safe_load`` only."""
    doc = copy.deepcopy(SHIPPED)
    doc["criteria"]["success"].pop("n")
    path = tmp_path / "bar.yaml"
    path.write_text(yaml.safe_dump(doc))
    monkeypatch.setattr(cli, "BAR_PATH", path)
    monkeypatch.setattr(cli, "EVAL_ROOT", tmp_path)
    (tmp_path / "runs" / "s").mkdir(parents=True)
    assert cli.main(["report", "s"]) == 2
    assert "bar_invalid" in capsys.readouterr().out
    assert not (tmp_path / "runs" / "reports").exists()
