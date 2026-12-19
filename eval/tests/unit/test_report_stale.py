"""``miassist-eval report --list-stale`` and the publish refusal (008 FR-008.20; FTASKS 10.5)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from miassist_eval import classes, cli, report


def _write(root: Path, name: str, summary: dict) -> None:
    (root / name).mkdir(parents=True)
    (root / name / "summary.json").write_text(json.dumps(summary))


def test_lists_only_reports_without_bar_schema(tmp_path: Path) -> None:
    root = tmp_path / "runs" / "reports"
    _write(root, "old", {"label": "old", "cells": []})
    _write(root, "new", {"label": "new", "bar_schema": "miassist.eval-bar/v2", "cells": []})
    assert report.stale_reports(root) == ["old"]


def test_publish_refuses_a_stale_report() -> None:
    with pytest.raises(classes.Refusal):
        report.publish({"label": "old", "cells": []})


def test_cli_list_stale(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    root = tmp_path / "runs" / "reports"
    _write(root, "old", {"label": "old", "cells": []})
    _write(root, "new", {"label": "new", "bar_schema": "miassist.eval-bar/v2", "cells": []})
    monkeypatch.setattr(cli, "EVAL_ROOT", tmp_path)
    assert cli.main(["report", "--list-stale"]) == 0
    out = capsys.readouterr().out
    assert "old: judged under bar v1" in out and "new:" not in out and "1 stale report" in out
