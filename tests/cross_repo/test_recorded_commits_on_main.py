"""Every producer commit miAssist records is on that producer's ``origin/main`` (train M-5).

The coordinator's lesson of 2026-11-30: miWorkbench vendored a copy whose source pin named a
producer train commit that a rebase had left off the producer's main. Local runs passed, because
the local clones still held the train branch; CI's checkout did not, and went red after the push.
``git show <commit>:<file>`` proves only that a clone holds the object.

This lists the commits miAssist records, read from where it records them, and requires each to be
reachable from the sibling's ``origin/main`` (``git merge-base --is-ancestor``):
- each app's OpenAPI snapshot and route index (``tests/fixtures/openapi/<app>{,.index}.json``);
- each app's eval reference (``eval/reference/openapi/<app>.json``, ``source: code:<app>@<commit>``);
- each README row's "copied at <commit>" for a file that app owns, the owner read from
  ``tests/contract/schema_ownership.OWNERSHIP`` (M-5 review R-2: the README's owner column, read by
  its first word, let a re-worded row drop out silently);
- each vendored JSON that names a commit (``src/miassist/vendored/<app>_*.json``; today
  miWorkbench's request schemas);
- each sibling citation's own commit (``tests/support/source_citations.SIBLING_LINES``).

``tests/unit/test_recorded_commits_inventory.py`` holds the list complete against those sources
and the per-row check wired, without siblings (M-5 review R-2).

The readers that ``git show`` a recorded commit call ``siblings.require_on_main`` too. Skips loudly
when a sibling is absent; fails under ``MIASSIST_REQUIRE_CROSS_REPO_CHECKS=1`` or
``MISTUDIO_REQUIRE_CROSS_REPO_CHECKS=1``.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from tests.contract.schema_ownership import OWNERSHIP, Vendored
from tests.support import answer_contracts as ac
from tests.support import siblings
from tests.support.source_citations import SIBLING_LINES

pytestmark = pytest.mark.cross_repo

REPO = Path(__file__).resolve().parents[2]
SIBLING = {s.key: s for s in siblings.SIBLINGS}
COPIED_AT = re.compile(r"copied at ([0-9a-f]{7,40})")
README_ROW = "docs/schemas/README.md row"


def readme_where(file: str) -> str:
    return f"{README_ROW} {file}"


def recorded(app: str) -> list[tuple[str, str]]:
    """``(where, commit)`` for every commit miAssist records for ``app``."""
    out: list[tuple[str, str]] = []
    for name in (f"{app}.json", f"{app}.index.json"):
        doc = json.loads((REPO / "tests" / "fixtures" / "openapi" / name).read_text())
        out.append((f"tests/fixtures/openapi/{name} commit", str(doc["commit"])))
    ref = json.loads((REPO / "eval" / "reference" / "openapi" / f"{app}.json").read_text())
    source = str(ref["source"])
    if source.startswith("code:"):
        out.append((f"eval/reference/openapi/{app}.json source", source.rsplit("@", 1)[1]))
    for file, entry in sorted(OWNERSHIP.items()):
        if not isinstance(entry, Vendored) or entry.sibling.key != app:
            continue
        found = COPIED_AT.search(ac.readme_row(file))
        assert found, f"the README row for {file} names no 'copied at <commit>'"
        out.append((readme_where(file), found.group(1)))
    for vendored in sorted((REPO / "src" / "miassist" / "vendored").glob(f"{app}_*.json")):
        commit = json.loads(vendored.read_text())["commit"]
        out.append((f"{vendored.relative_to(REPO)} commit", str(commit)))
    for written, (owner, _, _, at) in sorted(SIBLING_LINES.items()):
        if owner == app and at is not None:
            out.append((f"citation {written}", at))
    return out


@pytest.mark.parametrize("app", sorted(SIBLING))
def test_every_recorded_commit_is_on_the_producers_main(app: str) -> None:
    root = siblings.require_root(SIBLING[app], f"{app}'s recorded commits cannot be checked")
    rows = recorded(app)
    # Completeness is held by tests/unit/test_recorded_commits_inventory.py (M-5 review R-2); this
    # only refuses a run that read none of the app's README rows.
    assert any(
        where.startswith(README_ROW) for where, _ in rows
    ), f"no README row read for {app}: {rows}; the inventory would pass without its copies"
    for where, commit in rows:
        siblings.require_on_main(root, commit, where)
