"""FTDD §5.1 exit codes; ``bar confirm`` needs --yes and a baseline; ``manual new`` writes every
item not_run; ``publish`` writes figures only."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from miassist_eval import cli


def test_bar_confirm_without_a_baseline_refuses(tmp_path: Path) -> None:
    assert cli.main(["bar", "confirm", "--baseline", str(tmp_path / "none"), "--words", "ok"]) == 2


def approve_all(monkeypatch_bar: Path) -> None:
    for name in ("success", "first_useful_active", "calls_reduction", "cells"):
        args = ["bar", "approve", "--criterion", name, "--by", "operator", "--words", "as written"]
        assert cli.main([*args, "--yes"]) == 0


def test_bar_confirm_without_yes_writes_nothing(tmp_path: Path, monkeypatch) -> None:
    bar = tmp_path / "bar.yaml"
    bar.write_text(cli.BAR_PATH.read_text())
    monkeypatch.setattr(cli, "BAR_PATH", bar)
    approve_all(bar)
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "summary.json").write_text("{}")
    before = bar.read_text()
    assert cli.main(["bar", "confirm", "--baseline", str(tmp_path / "b"), "--words", "ok"]) == 2
    assert bar.read_text() == before
    assert (
        cli.main(["bar", "confirm", "--baseline", str(tmp_path / "b"), "--words", "ok", "--yes"])
        == 0
    )
    assert yaml.safe_load(bar.read_text())["status"] == "confirmed"


@pytest.mark.finding("F10")
def test_bar_confirm_refuses_while_a_criterion_is_provisional(tmp_path: Path, monkeypatch, capsys):
    bar = tmp_path / "bar.yaml"
    bar.write_text(cli.BAR_PATH.read_text())
    monkeypatch.setattr(cli, "BAR_PATH", bar)
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "summary.json").write_text("{}")
    before = bar.read_text()
    args = ["bar", "confirm", "--baseline", str(tmp_path / "b"), "--words", "ok", "--yes"]
    assert cli.main(args) == 2
    assert "bar_not_approved" in capsys.readouterr().out and bar.read_text() == before
    for name in ("success", "first_useful_active", "calls_reduction"):
        assert (
            cli.main(["bar", "approve", "--criterion", name, "--by", "op", "--words", "w", "--yes"])
            == 0
        )
    assert cli.main(args) == 2
    out = capsys.readouterr().out
    assert "bar_not_approved" in out and "cells" in out.splitlines()[-1]


@pytest.mark.finding("F10")
def test_bar_confirm_refuses_before_reading_anything_else(tmp_path: Path, monkeypatch, capsys):
    """Control 9.3 survivor: the loader's rule for a confirmed bar also refuses, so confirm's own
    check is pinned by refusing BEFORE the goal set is read."""
    from miassist_eval import goals

    bar = tmp_path / "bar.yaml"
    bar.write_text(cli.BAR_PATH.read_text())
    monkeypatch.setattr(cli, "BAR_PATH", bar)
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "summary.json").write_text("{}")

    def no_goals():
        raise AssertionError("confirm read the goal set before refusing")

    monkeypatch.setattr(goals, "load", no_goals)
    args = ["bar", "confirm", "--baseline", str(tmp_path / "b"), "--words", "ok", "--yes"]
    assert cli.main(args) == 2
    assert "bar_not_approved" in capsys.readouterr().out


@pytest.mark.finding("F10")
def test_bar_approve_prints_before_and_after_and_appends_one_approval(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    import yaml

    from miassist_eval import bar as barmod

    bar = tmp_path / "bar.yaml"
    bar.write_text(yaml.safe_dump({**barmod.load(cli.BAR_PATH), "approvals": []}, sort_keys=False))
    monkeypatch.setattr(cli, "BAR_PATH", bar)
    args = ["bar", "approve", "--criterion", "success", "--by", "Sean", "--words", "E15 as written"]
    before = bar.read_text()
    assert cli.main(args) == 2  # no --yes: printed, not written
    out = capsys.readouterr().out
    assert '"before"' in out and '"after"' in out and bar.read_text() == before
    assert cli.main([*args, "--yes"]) == 0
    doc = barmod.load(bar)
    assert len(doc["approvals"]) == 1
    entry = doc["approvals"][0]
    assert entry["criterion"] == "success" and entry["approved_by"] == "Sean"
    assert entry["words"] == "E15 as written" and len(entry["approved_on"]) == 10
    assert entry["criterion_sha256"] == barmod.criterion_digest(doc["criteria"]["success"])
    assert barmod.provisional(doc) == ["first_useful_active", "calls_reduction", "cells"]
    # an unknown criterion is refused by argparse (exit 2), nothing written
    with pytest.raises(SystemExit):
        cli.main(["bar", "approve", "--criterion", "speed", "--by", "x", "--words", "y", "--yes"])


def test_bar_approve_help_says_the_mirror_publishes_the_name_and_words(capsys) -> None:
    with pytest.raises(SystemExit):
        cli.main(["bar", "--help"])
    out = " ".join(capsys.readouterr().out.split())
    assert "public mirror publishes" in out and "--by" in out and "--words" in out


def test_manual_new_records_every_item_not_run(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "0xcc/evaluation").mkdir(parents=True)
    (tmp_path / "0xcc/evaluation/MANUAL_CHECK.md").write_text(
        (cli.REPO_ROOT / "0xcc/evaluation/MANUAL_CHECK.md").read_text()
    )
    monkeypatch.setattr(cli, "REPO_ROOT", tmp_path)
    assert cli.main(["manual", "new", "--release", "0.1.0", "--client", "claude-ai"]) == 0
    doc = yaml.safe_load((tmp_path / "0xcc/evaluation/manual/0.1.0/claude-ai.yaml").read_text())
    assert len(doc["items"]) >= 8 and {i["result"] for i in doc["items"]} == {"not_run"}


def test_publish_writes_figures_only(tmp_path: Path) -> None:
    summary = {
        "schema": "miassist.eval-report/v1",
        "bar_schema": "miassist.eval-bar/v2",
        "label": "r",
        "generated_utc": "t",
        "headings": [],
        "verdict": "BAR MET",
        "transcript": "secret words",
        "cells": [
            {
                "key": ["a", "b", "c", "d"],
                "successes": 9,
                "valid": 10,
                "bar_calls": {"median": 4},
                "app_answer": "operator data",
            }
        ],
    }
    (tmp_path / "summary.json").write_text(json.dumps(summary))
    assert cli.main(["publish", str(tmp_path)]) == 0
    for name in ("published.json", "PUBLISHED.md"):
        text = (tmp_path / name).read_text()
        assert "secret words" not in text and "operator data" not in text


def test_run_refuses_what_it_cannot_start_before_any_run(capsys) -> None:
    """O3 (2026-12-13): paid clients are held, the baseline surface waits on 8.1, and every goal
    needs an approved take; each is a refusal (exit 2) naming the cause, with zero runs."""
    assert cli.main(["run", "--tier", "1a"]) == 2
    assert "scripted: not runnable here" in capsys.readouterr().out
    assert cli.main(["run", "--tier", "1b", "--client", "claude_code"]) == 2
    assert "paid clients are held" in capsys.readouterr().out
    assert (
        cli.main(["run", "--tier", "1b", "--surface", "baseline", "--client", "local_openai"]) == 2
    )
    assert "pinned digests" in capsys.readouterr().out
    assert (
        cli.main(["run", "--tier", "1b", "--client", "local_openai", "--goals", "dataset-refund"])
        == 2
    )
    assert "none for ['dataset-refund']" in capsys.readouterr().out


def test_record_refuses_the_steering_goal_on_the_miassist_surface(
    capsys, vectors_without_steering
) -> None:
    """R1 review fix (OR1-002-4), 2026-11-16: "no live miAssist recording of the steering goal" is a
    refusal in ``record`` while the vendored vectors lack the steering rows, before anything else.
    """
    from miassist_eval import gpu_guard
    from tests.support import harness

    # Against vectors without the steering rows (OVN-miassist-int-5): the refusal's own premise.
    assert gpu_guard.goal_incomplete("steering", harness.gpu_list.__wrapped__())  # uncached
    code = cli.main(["record", "--goal", "tone-warmer", "--surface", "miassist"])
    out = capsys.readouterr().out
    assert code == 2 and "gpu_list_incomplete" in out
    # the dataset goal passes the same check and reaches the live-apps refusal instead
    code = cli.main(["record", "--goal", "dataset-refund", "--surface", "miassist"])
    out = capsys.readouterr().out
    assert code == 2 and "gpu_list_incomplete" not in out and "MIASSIST_EVAL_LIVE_APPS" in out


def test_record_takes_the_steering_goal_once_the_vectors_hold_it(capsys) -> None:
    """Integration (OVN-miassist-int-5): with Core's vendored vectors (56, the three ``/async/``
    steering rows) the steering goal passes the GPU-list check and reaches the live-apps refusal."""
    from miassist_eval import gpu_guard
    from tests.support import harness

    assert gpu_guard.goal_incomplete("steering", harness.gpu_list()) == []
    code = cli.main(["record", "--goal", "tone-warmer", "--surface", "miassist"])
    out = capsys.readouterr().out
    assert code == 2 and "gpu_list_incomplete" not in out and "MIASSIST_EVAL_LIVE_APPS" in out
