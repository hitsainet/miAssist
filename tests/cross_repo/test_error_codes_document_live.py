"""miAssist's copy of miWorkbench's error-code document is miWorkbench's file (train M-4; 5.6a).

``docs/schemas/miworkbench-error-codes-v1.json`` (W-4, WB-ERROR-CODES-DOC) is the list the
``miworkbench.<code>`` guidance keys are held to (``tests/contract/test_app_error_guidance.py``). The
copy must equal miWorkbench's committed file at ``origin/main`` and at the commit its README row
names, byte for byte, read from the sibling's git objects, never its working tree. A new
miWorkbench revision turns the first red until the copy is taken again.

Skips loudly when miWorkbench is absent; fails under ``MIASSIST_REQUIRE_CROSS_REPO_CHECKS=1`` or
``MISTUDIO_REQUIRE_CROSS_REPO_CHECKS=1``.
"""

from __future__ import annotations

import json
import subprocess

import pytest

from tests.contract.test_app_error_guidance import FILE, document_path
from tests.support import answer_contracts as ac
from tests.support import siblings

pytestmark = pytest.mark.cross_repo
PUBLISHED = "docs/schemas/" + FILE


def published(ref: str) -> bytes:
    root = siblings.require_root(siblings.MIWORKBENCH, f"{FILE} cannot be compared")
    siblings.require_on_main(root, ref, f"miWorkbench's {FILE}")
    shown = subprocess.run(
        ["git", "-C", str(root), "show", f"{ref}:{PUBLISHED}"], capture_output=True, check=False
    )
    assert shown.returncode == 0, f"miWorkbench has no {PUBLISHED} at {ref}"
    return shown.stdout


def test_the_copy_is_miworkbenchs_file_at_origin_main() -> None:
    mine, theirs = document_path().read_bytes(), published("origin/main")
    assert mine == theirs, (
        f"{FILE} (revision {json.loads(mine).get('revision')}) differs from miWorkbench's "
        f"origin/main (revision {json.loads(theirs).get('revision')}): copy it again, never edit it"
    )


def test_the_copy_is_the_file_at_its_readme_commit() -> None:
    commit, revision = ac.copied(ac.readme_row(FILE))
    assert document_path().read_bytes() == published(commit), f"miWorkbench at {commit}"
    assert json.loads(published(commit))["revision"] == revision
