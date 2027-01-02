"""Every sibling citation in ``src/miassist`` is classified, and miServer's are held to the pin
(2026-11-26; ``tests/support/source_citations.py``).

The source text is scanned, not a list: a code citation ``path.py:N`` (or ``N-M``), and a contract
pointer ``docs/schemas/<app>-answers-v1.json#/...``. Each code citation must be in ``CITED``; each
miServer one must be in ``MISERVER_LINES`` exactly as written (so a changed line number is a
reviewed change, re-checked against miServer by ``tests/cross_repo/test_miserver_citations_live.py``);
and a contract pointer resolves in the vendored copy when miAssist holds one. A citation split
across two lines would escape the scan, so it fails here.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from tests.support import response_shapes as rs
from tests.support.source_citations import CHECKED_AT, CITED, MISERVER_LINES, SIBLING_LINES

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "miassist"
LINE = re.compile(r"(?<![\w/.-])((?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.py):(\d+)(?:-(\d+))?")
POINTER = re.compile(r"docs/schemas/([a-z]+-answers-v1\.json)#(/[^\s`]+)")
WRAPPED = re.compile(r"\.py:\s*\n")


def scan() -> tuple[list[tuple[str, str, str]], list[tuple[str, str, str]]]:
    """``(src file, cited path, as written)`` for each code citation; ``(src file, file, pointer)``
    for each contract pointer."""
    lines: list[tuple[str, str, str]] = []
    pointers: list[tuple[str, str, str]] = []
    for path in sorted(SRC.rglob("*.py")):
        text, rel = path.read_text(), path.relative_to(SRC).as_posix()
        lines += [(rel, m.group(1), m.group(0)) for m in LINE.finditer(text)]
        pointers += [(rel, m.group(1), m.group(2)) for m in POINTER.finditer(text)]
    return lines, pointers


def test_the_scan_finds_both_kinds() -> None:
    lines, pointers = scan()
    assert len(lines) >= 30 and len(pointers) >= 4, (len(lines), len(pointers))


def test_every_code_citation_is_classified() -> None:
    lines, _ = scan()
    found = {(rel, cited) for rel, cited, _ in lines}
    assert not found - set(
        CITED
    ), f"classify in tests/support/source_citations.py: {found - set(CITED)}"
    assert not set(CITED) - found, f"stale CITED entries: {set(CITED) - found}"


def test_every_miserver_code_citation_is_pinned_as_written() -> None:
    lines, _ = scan()
    written = {w for rel, cited, w in lines if CITED[(rel, cited)] == "miserver"}
    assert written == set(MISERVER_LINES), (
        f"not in MISERVER_LINES: {written - set(MISERVER_LINES)}; "
        f"stale: {set(MISERVER_LINES) - written}"
    )


def test_every_other_sibling_code_citation_is_pinned_as_written() -> None:
    """miWorkbench's, miDataworks' and miForge's citations are held like miServer's (train M-3
    review, 2026-11-29): each as written is in ``SIBLING_LINES`` under the app ``CITED`` names, so
    a changed line number is a reviewed change, re-checked by
    ``tests/cross_repo/test_sibling_citations_live.py``."""
    lines, _ = scan()
    written = {
        w: CITED[(rel, cited)] for rel, cited, w in lines if CITED[(rel, cited)] != "miserver"
    }
    assert set(written) == set(SIBLING_LINES), (
        f"not in SIBLING_LINES: {set(written) - set(SIBLING_LINES)}; "
        f"stale: {set(SIBLING_LINES) - set(written)}"
    )
    assert {w: SIBLING_LINES[w][0] for w in written} == written


def test_citations_were_checked_at_every_current_snapshot_pin() -> None:
    """A re-vendor that moves a snapshot's ``commit`` re-targets every citation read at the pin
    (2026-12-21: twelve drifted unseen after pins moved, caught only by a cross-repo run). Each
    app's ``CHECKED_AT`` must equal its snapshot commit, so the move cannot land without the
    cross-repo citation check being re-run and its commit recorded."""
    at_pin = {"miserver"} | {e[0] for e in SIBLING_LINES.values() if e[3] is None}
    pins = {app: str(rs.snapshot(app)["commit"]) for app in sorted(at_pin)}
    stale = {
        app: (CHECKED_AT.get(app), pin) for app, pin in pins.items() if CHECKED_AT.get(app) != pin
    }
    assert not stale, (
        f"snapshot pin moved without re-checking citations (checked, pin): {stale}; run "
        "tests/cross_repo/test_*citations_live.py with the siblings present, re-pin what fails, "
        "then update CHECKED_AT in tests/support/source_citations.py"
    )


def test_a_restated_value_is_the_one_its_citation_anchors() -> None:
    """Three constants restate a sibling's value beside its citation; each anchor holds that value,
    so the cross-repo check of the anchor is a check of miAssist's constant too."""
    import miassist.tools  # noqa: F401  (the tool registry first: the playbook modules import it)
    from miassist.playbooks.dataset.recipe import DATASET_NAME_PATTERN
    from miassist.playbooks.dataset.tools import REPO_ID
    from miassist.playbooks.detector_probe.defaults import MAX_UNSAMPLED_ROWS

    assert SIBLING_LINES["schemas/publishing.py:19"][2] == f'REPO_ID_PATTERN = r"{REPO_ID}"'
    assert SIBLING_LINES["models/dataset.py:18"][2] == (
        f'DATASET_NAME_PATTERN = "{DATASET_NAME_PATTERN.pattern}"'
    )
    assert SIBLING_LINES["schemas/probe_monitor.py:64"][2] == (
        f"MAX_UNSAMPLED_EVAL_ROWS: int = {MAX_UNSAMPLED_ROWS}"
    )


def test_no_citation_is_split_across_lines() -> None:
    split = [
        p.relative_to(SRC).as_posix() for p in SRC.rglob("*.py") if WRAPPED.search(p.read_text())
    ]
    assert not split, f"write each citation on one line, so the scan reads it: {split}"


def resolve(doc: Any, pointer: str) -> Any:
    node = doc
    for part in pointer.lstrip("/").split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        node = node[int(part)] if isinstance(node, list) else node[part]
    return node


@pytest.mark.parametrize("pointer", sorted({p for _, _, p in scan()[1]}))
def test_a_contract_pointer_resolves_in_the_vendored_copy(pointer: str) -> None:
    files = {f for _, f, p in scan()[1] if p == pointer}
    for file in files:
        copy = ROOT / "docs" / "schemas" / file
        if not copy.is_file():
            pytest.skip(f"{file} is not vendored on this branch: the cross-repo test resolves it")
        assert resolve(json.loads(copy.read_text()), pointer) is not None
