"""The payload vectors' README row says what the vendored file is (train M-3, 2026-11-29).

Before M-3 the row read "copied at fdb53989a ..., 56 vectors" while the file held 58 (044's W1 came
in with a later re-pin) and no test read the row. The row now names the commit the bytes were copied
at and the vector count; this test holds the count to the file, and
``tests/cross_repo/test_approval_payload_vectors.py`` holds the commit to miWorkbench's history.
"""

from __future__ import annotations

import json
import re

from tests.support import answer_contracts as ac
from tests.support.vectors import VECTORS_FILE

#: The vectors row says "copied at <commit>, <n> vectors".
ROW = re.compile(r"copied at ([0-9a-f]{7,40}), (\d+) vectors")


def row_says() -> tuple[str, int]:
    found = ROW.search(ac.readme_row(VECTORS_FILE.name))
    assert found, f"the {VECTORS_FILE.name} row does not say 'copied at <commit>, <n> vectors'"
    return found.group(1), int(found.group(2))


def test_the_rows_count_is_the_files() -> None:
    _, count = row_says()
    assert count == len(json.loads(VECTORS_FILE.read_text())["vectors"])
