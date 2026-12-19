"""Every miWorkbench, miDataworks and miForge code citation in ``src/miassist`` says what it claims
(train M-3 review, 2026-11-29; ``tests/support/source_citations.py``'s ``SIBLING_LINES``).

Before this, only miServer's citations were held to their pin, so the other apps' line numbers
drifted unseen: at the M-3 pins eight of twenty-one cited the wrong lines, and three named a commit
(``dcec0cb``, ``58087b1``) that is on no producer's ``origin/main``, so no fresh clone could check
them. Each citation is read from the sibling's own repository (``git show <commit>:<file>``; nothing
is written in the sibling) at the commit its entry names, or else at the commit miAssist's snapshot
of that app is pinned at, and its anchor text must be inside the cited lines.

Skips loudly when a sibling is absent; fails under ``MIASSIST_REQUIRE_CROSS_REPO_CHECKS=1`` or
``MISTUDIO_REQUIRE_CROSS_REPO_CHECKS=1``.
"""

from __future__ import annotations

import re
import subprocess
from functools import cache

import pytest

from tests.support import response_shapes as rs
from tests.support import siblings
from tests.support.source_citations import SIBLING_LINES

pytestmark = pytest.mark.cross_repo
RANGE = re.compile(r":(\d+)(?:-(\d+))?$")
SIBLING = {
    "miworkbench": siblings.MIWORKBENCH,
    "midataworks": siblings.MIDATAWORKS,
    "miforge": siblings.MIFORGE,
}


@cache
def shown(app: str, commit: str, path: str) -> str:
    root = siblings.require_root(SIBLING[app], f"{app}'s citations cannot be checked")
    siblings.require_on_main(root, commit, f"{app}'s citation of {path}")
    done = subprocess.run(
        ["git", "-C", str(root), "show", f"{commit}:{path}"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, f"{app} has no {path} at {commit}: {done.stderr.strip()}"
    return done.stdout


@pytest.mark.parametrize("written", sorted(SIBLING_LINES))
def test_each_sibling_code_citation_holds_its_anchor(written: str) -> None:
    app, path, anchor, at = SIBLING_LINES[written]
    commit = at or str(rs.snapshot(app)["commit"])
    found = RANGE.search(written)
    assert found, written
    first = int(found.group(1))
    last = int(found.group(2) or first)
    lines = shown(app, commit, path).splitlines()
    assert last <= len(lines), f"{written}: {app}'s {path} has {len(lines)} lines at {commit}"
    cited = "\n".join(lines[first - 1 : last])
    assert anchor in cited, (
        f"{written}: {anchor!r} is not in lines {first}-{last} of {app}'s {path} at {commit}; "
        "re-pin the citation"
    )
