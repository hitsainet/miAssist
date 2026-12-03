"""The inventory of recorded producer commits is complete and wired (train M-5 review R-2).

``tests/cross_repo/test_recorded_commits_on_main.py`` is the one check that every producer commit
miAssist records is on the producer's ``origin/main``: several readers ``git archive`` the
snapshot's commit without calling ``siblings.require_on_main`` themselves. As built, its README
reader matched the owner column by its first word, and its only vacuity guard (``len(rows) >= 3``)
was met by the three fixed sources alone. Seven controls survived with the siblings present: a
re-worded owner cell whose commit was off main (I1), and the README rows, the citations, the request
schemas or the eval references never read, the guard at 0, or the per-row check removed (I2 to I7).

These run in every run, siblings or not. The sources are found from the files themselves (each
pinned snapshot, eval reference and vendored JSON on disk; each ``vendored`` row of the README;
each citation with its own commit), not from the inventory's own selection.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from tests.cross_repo import test_recorded_commits_on_main as inv
from tests.support import siblings
from tests.support.source_citations import SIBLING_LINES
from tests.unit.test_require_on_main import git

REPO = Path(__file__).resolve().parents[2]
APPS = sorted(s.key for s in siblings.SIBLINGS)
VENDORED_ROW = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*vendored\b")


def recorded() -> dict[str, list[tuple[str, str]]]:
    return {app: inv.recorded(app) for app in APPS}


def test_every_pinned_snapshot_and_index_is_inventoried() -> None:
    found = recorded()
    files = sorted((REPO / "tests" / "fixtures" / "openapi").glob("*.json"))
    assert len(files) == 2 * len(APPS), [f.name for f in files]
    for path in files:
        app = path.name.split(".", 1)[0]
        commit = str(json.loads(path.read_text())["commit"])
        assert (f"tests/fixtures/openapi/{path.name} commit", commit) in found[app], path.name


def test_every_eval_reference_is_inventoried() -> None:
    found = recorded()
    files = sorted((REPO / "eval" / "reference" / "openapi").glob("*.json"))
    assert [f.stem for f in files] == APPS
    for path in files:
        source = str(json.loads(path.read_text())["source"])
        match = re.fullmatch(r"code:([a-z]+)@([0-9a-f]{7,40})", source)
        assert match and match.group(1) == path.stem, f"{path.name}: source {source!r}"
        where = f"eval/reference/openapi/{path.name} source"
        assert (where, match.group(2)) in found[path.stem], path.name


def test_every_vendored_readme_row_is_inventoried_once() -> None:
    """Every ``vendored`` row of the README, whatever its owner cell says, is in exactly one
    producer's list with the commit its "copied at" names (control I1: a re-worded owner)."""
    found = recorded()
    rows = {
        m.group(1): line
        for line in (REPO / "docs" / "schemas" / "README.md").read_text().splitlines()
        if (m := VENDORED_ROW.match(line))
    }
    assert rows, "no vendored row in docs/schemas/README.md: the check would pass vacuously"
    for file, line in sorted(rows.items()):
        copied = inv.COPIED_AT.search(line)
        assert copied, f"{file}: no 'copied at <commit>'"
        owners = [app for app in APPS if (inv.readme_where(file), copied.group(1)) in found[app]]
        assert len(owners) == 1, f"{file} (copied at {copied.group(1)}) is inventoried by {owners}"
    for app in APPS:
        assert any(where.startswith(inv.README_ROW) for where, _ in found[app]), app


def test_every_vendored_json_commit_is_inventoried() -> None:
    found = recorded()
    named = [
        path
        for path in sorted((REPO / "src" / "miassist" / "vendored").glob("*.json"))
        if "commit" in json.loads(path.read_text())
    ]
    assert named, "no vendored JSON names a commit: the check would pass vacuously"
    for path in named:
        row = (f"{path.relative_to(REPO)} commit", str(json.loads(path.read_text())["commit"]))
        assert sum(row in rows for rows in found.values()) == 1, row


def test_every_citation_with_its_own_commit_is_inventoried() -> None:
    found = recorded()
    own = {w: (app, at) for w, (app, _, _, at) in SIBLING_LINES.items() if at is not None}
    assert own, "no citation names its own commit: the check would pass vacuously"
    for written, (app, at) in sorted(own.items()):
        assert (f"citation {written}", at) in found[app], written


@pytest.fixture()
def scratch(tmp_path: Path) -> dict[str, str]:
    """main: a <- b (``origin/main`` at b); a train commit t off a, never merged."""
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "a")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "b")
    b = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "update-ref", "refs/remotes/origin/main", b)
    git(tmp_path, "checkout", "-q", "-b", "train", "HEAD~1")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "t")
    t = git(tmp_path, "rev-parse", "HEAD")
    return {"root": str(tmp_path), "b": b[:10], "t": t[:10]}


def test_the_inventory_refuses_one_row_off_main(
    scratch: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The per-row check is wired (control I7): the producer test itself, run on a scratch
    repository, passes with every row on main and fails on the one planted row that is not."""
    root = Path(scratch["root"])
    monkeypatch.setattr(siblings, "require_root", lambda sibling, consequence: root)
    on_main = [(inv.readme_where("x.json"), scratch["b"]), ("snapshot", scratch["b"])]
    monkeypatch.setattr(inv, "recorded", lambda app: on_main)
    inv.test_every_recorded_commit_is_on_the_producers_main("miforge")
    planted = [*on_main, ("planted row", scratch["t"])]
    monkeypatch.setattr(inv, "recorded", lambda app: planted)
    with pytest.raises(AssertionError, match=r"planted row: .* is not on"):
        inv.test_every_recorded_commit_is_on_the_producers_main("miforge")
    # A run that read none of the app's README rows is refused, whatever else it read.
    monkeypatch.setattr(inv, "recorded", lambda app: on_main[1:])
    with pytest.raises(AssertionError, match="no README row read"):
        inv.test_every_recorded_commit_is_on_the_producers_main("miforge")
