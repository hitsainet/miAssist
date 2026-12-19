"""Every threshold has a source (008 FR-008.21; FTASKS 12.1): the register reads live values,
names a source or an experiment, and a scan fails on an unregistered numeric constant."""

from __future__ import annotations

import importlib
import math
import re
import shutil
from pathlib import Path

import pytest

from miassist import thresholds
from miassist.guidance.loader import Guidance
from miassist.playbooks.steering import fluency
from tests.support.threshold_scan import numeric_constants


def _path(module: str) -> Path:
    return Path(importlib.import_module(module).__file__ or "")


def unregistered(modules: tuple[str, ...], register: tuple[thresholds.Entry, ...]) -> list[str]:
    held = {(e.module, e.attribute, e.key) for e in register}
    whole = {(e.module, e.attribute) for e in register if e.key is None}
    missing = []
    for module in modules:
        for attr, keys in numeric_constants(_path(module)).items():
            if (module, attr) in whole:
                continue
            for key in keys:
                if (module, attr, key) not in held:
                    missing.append(f"{module}.{attr}" + (f"[{key}]" if key else ""))
    return sorted(set(missing))


def test_every_numeric_constant_in_the_scanned_modules_is_registered() -> None:
    assert unregistered(thresholds.SCANNED, thresholds.REGISTER) == []


@pytest.mark.parametrize("entry", thresholds.REGISTER, ids=lambda e: e.name)
def test_each_entry_reads_a_live_value_and_has_a_source(entry: thresholds.Entry) -> None:
    value = entry.value()
    assert value is not None
    assert entry.source.strip()
    if entry.kind == "to_be_measured":
        assert entry.experiment and entry.experiment.strip()
        assert "provisional" in entry.label()
    assert entry.label()


def test_the_scan_catches_an_unregistered_constant(tmp_path: Path, monkeypatch) -> None:
    """The scan is not vacuous: a copy of a scanned module with one new constant is red."""
    src = _path(thresholds.SCANNED[0])
    copy = tmp_path / "copy_mod.py"
    shutil.copy(src, copy)
    copy.write_text(copy.read_text() + "\nNEW_CUTOFF = 0.42\n")
    assert numeric_constants(copy)["NEW_CUTOFF"] == [None]
    assert "NEW_CUTOFF" not in numeric_constants(src)


def test_verdict_rule_states_the_live_cut_offs_and_that_they_are_provisional() -> None:
    """12.3: the rule shown to the person says provisional, and its numbers are the module's."""
    words = Guidance().playbooks["steering"].texts["verdict.rule"]
    for attr in ("LOOP_AT", "SCRIPTS_MAX", "NEW_SCRIPTS_MAX"):
        assert thresholds.entry(f"{thresholds.STEERING}.fluency", attr).kind == "to_be_measured"
    assert "provisional" in words
    spoken = {"half": 0.5, "three": 3, "two": 2}
    assert math.isclose(fluency.LOOP_AT, spoken["half"]) and "half or more" in words
    assert fluency.LOOP_N == spoken["three"] and "three-word runs" in words
    assert fluency.SCRIPTS_MAX == spoken["three"] and "three or more scripts" in words
    assert fluency.NEW_SCRIPTS_MAX == spoken["two"] and re.search(r"\btwo or more\b", words)
    assert fluency.RULE in words
