"""``siblings.require_on_main`` refuses a commit that is not on ``origin/main`` (train M-5).

Every cross-repo reader of a recorded producer commit trusts this one helper. Train M-5's control
AN7 made it assert nothing, and no test noticed: the readers' own tests need a sibling with a commit
off main to tell. This runs it against a scratch repository with such a commit, so it is checked in
every run, siblings or not.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests.support import siblings


def git(repo: Path, *args: str) -> str:
    env = {
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@localhost",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@localhost",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_SYSTEM": "/dev/null",
        "PATH": "/usr/bin:/bin:/usr/local/bin",
    }
    done = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, env=env, check=True
    )
    return done.stdout.strip()


@pytest.fixture()
def repo(tmp_path: Path) -> dict[str, str]:
    """main: a <- b (``origin/main`` at b); a train commit t off a, never merged; c after b, local."""
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "a")
    a = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "b")
    b = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "update-ref", "refs/remotes/origin/main", b)
    git(tmp_path, "checkout", "-q", "-b", "train", a)
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "t")
    t = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "checkout", "-q", "main")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "c")
    c = git(tmp_path, "rev-parse", "HEAD")
    return {"root": str(tmp_path), "a": a, "b": b, "t": t, "c": c}


@pytest.mark.parametrize("name", ["a", "b"])
def test_a_commit_on_origin_main_passes(repo: dict[str, str], name: str) -> None:
    siblings.require_on_main(Path(repo["root"]), repo[name][:10], "on main")


@pytest.mark.parametrize("name", ["t", "c"])
def test_a_commit_off_origin_main_is_refused(repo: dict[str, str], name: str) -> None:
    """``t``: a train commit the clone holds (``git show`` works); ``c``: a local commit after
    ``origin/main``. Neither is reachable from ``origin/main``."""
    with pytest.raises(AssertionError, match=r"is not on .*origin/main"):
        siblings.require_on_main(Path(repo["root"]), repo[name][:10], "off main")


def test_an_unknown_commit_is_refused(repo: dict[str, str]) -> None:
    with pytest.raises(AssertionError, match="is not on"):
        siblings.require_on_main(Path(repo["root"]), "0123456789", "unknown")
