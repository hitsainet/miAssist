"""Every ENH-018 finding with a fix is reproduced by a marked test (FR-008.19, BR-001).

A test names the finding it reproduces with ``@pytest.mark.finding("F2")`` (or a module-level
``pytestmark``). This file reads the marks from the test sources of both suites (``tests/`` and
``eval/tests/``) and requires at least one per finding that has a fix. Findings without a fix are
listed with the findings section that states why, so the list of ids is total.

The scan fails closed: an id that is not a known finding, or a ``finding`` mark whose argument is
not a string literal, is itself a failure, so a typo cannot hide a missing reproduction.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SUITES = (ROOT / "tests", ROOT / "eval" / "tests")

# Confirmed or partial findings with a fix (findings `research/miAssist-findings.md`, verdict table).
WITH_FIX = frozenset(
    {"F1", "F2", "F3", "F6", "F7", "F8", "F9", "F10", "F12", "N1", "N2", "N3", "N5"}
)

# Findings with no fix of their own, each with the findings section that says why.
WITHOUT_FIX = {
    "F4": "verdict table F4: confirmed, a fact with no fix (FPRD FR-008.11 states it in the caveat)",
    "F5": "verdict table F5: refuted (withdrawn); words only, through the caveat text",
    "F11": "verdict table F11: convention (FPRD F1, PE-13); method text states it",
    "F13": "verdict table F13: convention; miDataworks' C-3 is zero-tolerance too",
    "N4": "verdict table N4: miWorkbench's defect (057), read by no miAssist rule",
}

KNOWN = WITH_FIX | frozenset(WITHOUT_FIX)


def _is_finding_mark(node: ast.AST) -> bool:
    """``pytest.mark.finding`` or ``mark.finding``, the callee of a ``finding(...)`` mark."""
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "finding"
        and (
            (isinstance(node.value, ast.Attribute) and node.value.attr == "mark")
            or (isinstance(node.value, ast.Name) and node.value.id == "mark")
        )
    )


def marks_in(source: str, where: str) -> tuple[dict[str, list[str]], list[str]]:
    """Map finding id -> places marked, and the list of malformed marks."""
    found: dict[str, list[str]] = {}
    bad: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and _is_finding_mark(node.func):
            if not node.args:
                bad.append(f"{where}:{node.lineno}: finding mark without an id")
            for arg in node.args:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    found.setdefault(arg.value, []).append(f"{where}:{node.lineno}")
                else:
                    bad.append(f"{where}:{node.lineno}: finding id is not a string literal")
    return found, bad


def collect() -> tuple[dict[str, list[str]], list[str]]:
    found: dict[str, list[str]] = {}
    bad: list[str] = []
    for suite in SUITES:
        for path in sorted(suite.rglob("test_*.py")):
            if path == Path(__file__).resolve():
                continue
            got, wrong = marks_in(path.read_text(encoding="utf-8"), str(path.relative_to(ROOT)))
            bad += wrong
            for k, v in got.items():
                found.setdefault(k, []).extend(v)
    return found, bad


def test_the_scanner_reads_both_mark_forms() -> None:
    src = (
        "import pytest\nfrom pytest import mark\n"
        "pytestmark = pytest.mark.finding('F1')\n"
        "@pytest.mark.finding('F2', 'N1')\ndef test_a(): ...\n"
        "@mark.finding('F3')\ndef test_b(): ...\n"
        "@pytest.mark.finding(x)\ndef test_c(): ...\n"
    )
    found, bad = marks_in(src, "x.py")
    assert set(found) == {"F1", "F2", "N1", "F3"}
    assert len(bad) == 1


def test_every_finding_with_a_fix_has_a_marked_test() -> None:
    found, bad = collect()
    assert not bad, bad
    unknown = sorted(set(found) - KNOWN)
    assert not unknown, f"finding marks naming no known finding: {unknown}"
    missing = sorted(WITH_FIX - set(found))
    assert not missing, f"findings with a fix and no marked test: {missing}"


def test_the_two_lists_are_disjoint_and_name_their_section() -> None:
    assert not WITH_FIX & set(WITHOUT_FIX)
    assert all(why.startswith("verdict table ") for why in WITHOUT_FIX.values())
