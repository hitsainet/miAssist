"""Every evaluation threshold has a source (008 FR-008.21; FTASKS 12.1 and 12.3)."""

from __future__ import annotations

import ast
import importlib
from pathlib import Path

import pytest
import yaml

from miassist_eval import thresholds
from miassist_eval.cli import BAR_PATH

BAR = yaml.safe_load(BAR_PATH.read_text())


def _numeric(path: Path) -> set[str]:
    out = set()
    for stmt in ast.parse(path.read_text()).body:
        target = (
            stmt.targets[0]
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1
            else stmt.target if isinstance(stmt, ast.AnnAssign) and stmt.value is not None else None
        )
        value = stmt.value if target is not None else None
        if not isinstance(target, ast.Name) or value is None:
            continue
        nodes = [value]
        found = False
        while nodes:
            node = nodes.pop()
            if isinstance(node, ast.Constant):
                found |= isinstance(node.value, (int, float)) and not isinstance(node.value, bool)
            elif isinstance(node, ast.UnaryOp):
                nodes.append(node.operand)
            elif isinstance(node, (ast.Tuple, ast.List, ast.Set)):
                nodes += node.elts
            elif isinstance(node, ast.Dict):
                nodes += node.values
        if found:
            out.add(target.id)
    return out


def unregistered(register: tuple[thresholds.Entry, ...]) -> list[str]:
    held = {(e.module, e.attribute) for e in register if e.module}
    missing = []
    for module in thresholds.SCANNED:
        path = Path(importlib.import_module(module).__file__ or "")
        missing += [f"{module}.{a}" for a in _numeric(path) if (module, a) not in held]
    return sorted(missing)


def test_every_numeric_constant_is_registered() -> None:
    assert unregistered(thresholds.REGISTER) == []


def test_every_bar_threshold_is_registered() -> None:
    held = {e.bar_path for e in thresholds.REGISTER if e.bar_path}
    for criterion, body in BAR["criteria"].items():
        for name, value in body.items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                assert f"criteria.{criterion}.{name}" in held, (criterion, name)


@pytest.mark.parametrize("entry", thresholds.REGISTER, ids=lambda e: e.name)
def test_each_entry_reads_live_and_has_a_source(entry: thresholds.Entry) -> None:
    assert entry.value(BAR) is not None and entry.source.strip()
    if entry.kind == "to_be_measured":
        assert entry.experiment and "provisional" in entry.label()


def test_a_deleted_registration_is_caught() -> None:
    reduced = tuple(e for e in thresholds.REGISTER if e.attribute != "LOOP_STREAK")
    assert unregistered(reduced) == ["miassist_eval.score.LOOP_STREAK"]


def test_report_prints_each_criterions_source() -> None:
    from miassist_eval import report

    sources = thresholds.criterion_sources(BAR)
    assert sources["success"][0].startswith("n = 30: operator decision")
    assert any("lower_bound = 0.75" in s for s in sources["success"])
    assert any("seconds = 600: provisional" in s for s in sources["first_useful_active"])
    text = report.render(
        {
            "label": "x",
            "generated_utc": "2026-12-18T12:00:00+00:00",
            "headings": [],
            "verdict": "NOT MEASURED",
            "criteria_status": {"success": "provisional"},
            "criteria_sources": sources,
            "cells": [],
            "rejected": [],
        }
    )
    assert "  - n = 30: operator decision" in text
