"""The hand-written answer records are gone and cannot come back (ENH-013 006-4; FR-006.12, MA7).

Until 2026-11-28 an app not yet reading its sibling's published answer contract answered from hand
records: ``tests/fixtures/openapi/responses.json`` (miServer 18, miDataworks 34, miWorkbench 44 and
miForge 9 at their most; BRD-MIASSIST-SHAPES-001 §8), the overlays under
``tests/fixtures/openapi/response_sources/`` and the script that wrote them. Every app is now
``vendored`` (``answer_contracts.ANSWER_SOURCES``), so each removed path must be absent and no file
under ``src/``, ``tests/``, ``eval/`` or ``scripts/`` may name one (M18 restores ``responses.json``).
"""

from __future__ import annotations

from pathlib import Path

from tests.support import answer_contracts as ac

ROOT = Path(__file__).resolve().parents[2]
#: Every path the removal deleted (FTDD §6.7), relative to the repository.
REMOVED = (
    "tests/fixtures/openapi/responses.json",
    "tests/fixtures/openapi/response_sources",
    "scripts/snapshot_shapes.py",
    "tests/unit/test_snapshot_shapes_keeps_hand_entries.py",
    "tests/cross_repo/test_miserver_hand_shapes_live.py",
)
#: The names a reference would use. Built so this file does not name them itself.
NAMES = ("responses" + ".json", "response" + "_sources", "snapshot" + "_shapes")
SCANNED = ("src", "tests", "eval", "scripts")
SUFFIXES = (".py", ".json", ".yaml", ".yml", ".toml", ".txt", ".cfg", ".ini", ".sh")


def test_every_app_is_vendored() -> None:
    assert all(ac.vendored(app) for app in ac.APPS), ac.ANSWER_SOURCES


def test_the_removed_paths_are_absent() -> None:
    present = [p for p in REMOVED if (ROOT / p).exists()]
    assert not present, f"the hand-record machinery is back: {present}"


def test_nothing_names_the_removed_files() -> None:
    found: list[str] = []
    scanned = 0
    for top in SCANNED:
        for path in sorted((ROOT / top).rglob("*")):
            if not path.is_file() or path.suffix not in SUFFIXES or "__pycache__" in path.parts:
                continue
            if path.resolve() == Path(__file__).resolve():
                continue
            scanned += 1
            text = path.read_text(errors="replace")
            found += [f"{path.relative_to(ROOT)}: {n}" for n in NAMES if n in text]
    assert scanned > 300, f"the scan read {scanned} files: it would pass vacuously"
    assert not found, found
