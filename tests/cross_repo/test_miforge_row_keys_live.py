"""miForge's WSP list rows in miAssist's copy are the rows miForge's live route table types (020
FR-020.26; ENH-013 006-4; train M-4).

The two WSP lists (``GET /api/v1/wsp/endpoints``, ``GET /api/v1/wsp/runs``) were untyped dicts
before miForge's answer contract. Until train M-4 this test read the keys miForge pinned for their
rows in a plain-data test module (``backend/tests/support/wsp_list_keys.py``). miForge deletes that
module and its two tests in F-4 (021 FTASKS 11.3, 11.4; DEBT-PLAN-1129 item 6), which would have
turned this test red. So it now reads a live, typed source instead: miForge's own contract builder
(``schemas.answers_contract.answers_contract()``), which builds the answers from a freshly created
app's route table and its Pydantic answer models (``WspEndpointRow``, ``WspRunRow``). It runs in
miForge's own interpreter from a ``git archive``, nothing is written in the sibling, and it imports
nothing under miForge's ``tests/``.

The row of each list in miAssist's copy must carry exactly the keys the live build gives:
- at the commit the copy was taken at (its README row): the copy is what miForge's code serves;
- at the sibling's head (``HEAD``, or ``MIASSIST_SNAPSHOT_REF_MIFORGE``, as
  ``test_openapi_live.py`` reads it): a row key miForge adds or drops after the pin is seen here.

Revision 5 (miForge ``06b8bc1e``) added ``editor_wait_since`` to the run rows.
"""

from __future__ import annotations

import json
import os
import subprocess
from functools import cache

import pytest
from scripts import snapshot_openapi as snap

from tests.support import answer_contracts as ac
from tests.support import response_shapes as rs
from tests.support import siblings

pytestmark = pytest.mark.cross_repo

#: Each WSP list route and the key of its rows in the answer.
LISTS = {"GET /api/v1/wsp/endpoints": "endpoints", "GET /api/v1/wsp/runs": "runs"}

LIVE_ROWS = r"""
import json, sys
sys.path.insert(0, ".")
from schemas import answers_contract
lists = json.loads(sys.argv[1])
doc = answers_contract.answers_contract()
defs = doc["$defs"]
def named(ref):
    return defs[ref.rsplit("/", 1)[-1]]
out = {}
for route, items in lists.items():
    answer = named(doc["responses"][route]["200"]["$ref"])
    out[route] = sorted(named(answer["properties"][items]["items"]["$ref"])["properties"])
sys.stdout.write("\n@@ROWS@@" + json.dumps(out))
"""


def head_ref() -> str:
    return os.environ.get("MIASSIST_SNAPSHOT_REF_MIFORGE", "HEAD")


@cache
def live_rows(at: str) -> tuple[dict[str, list[str]], str]:
    """The row keys of each list, as miForge's live route table types them at ``at``."""
    root = siblings.require_root(siblings.MIFORGE, "miforge's typed list rows cannot be read")
    commit = ac.copied(ac.readme_row(ac.FILES["miforge"]))[0] if at == "pinned" else head_ref()
    if at == "pinned":
        siblings.require_on_main(root, commit, "miForge's README commit")
    tree, _ = snap.export(snap.RECIPES["miforge"]["folder"], commit, repo=root)
    scratch = tree / ".rows-data"
    done = subprocess.run(
        [str(snap.interpreter("miforge", root)), "-B", "-c", LIVE_ROWS, json.dumps(LISTS)],
        cwd=tree / snap.RECIPES["miforge"]["cwd"],
        env={
            **os.environ,
            **snap.IMPORT_ENV,
            "DATA_DIR": str(scratch),
            "HF_HOME": str(scratch / "hf"),
            "HF_CACHE_DIR": str(scratch / "hf"),
        },
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert "@@ROWS@@" in done.stdout, f"miforge at {commit}: {done.stderr[-2000:]}"
    rows: dict[str, list[str]] = json.loads(done.stdout.split("@@ROWS@@", 1)[1])
    return rows, commit


def copy_row(route: str) -> list[str]:
    """The row keys of ``route``'s list in miAssist's copy of miForge's contract."""
    method, template = route.split(" ", 1)
    shape = rs.schema_for("miforge", method, template, 200)
    assert shape is not None, f"miAssist's copy of miForge's contract has no answer for {route}"
    item = rs.at(shape, LISTS[route], "[]")["properties"]
    return sorted(item)


@pytest.mark.parametrize("at", ["pinned", "head"])
@pytest.mark.parametrize("route", sorted(LISTS))
def test_miforge_wsp_list_rows_are_the_live_typed_rows(route: str, at: str) -> None:
    rows, commit = live_rows(at)
    assert rows.get(route), f"miForge at {commit} types no row for {route}: it would pass vacuously"
    mine = copy_row(route)
    assert mine == rows[route], (
        f"{route}: miAssist's copy differs from miForge's typed rows at {commit}: "
        f"missing {sorted(set(rows[route]) - set(mine))}, extra {sorted(set(mine) - set(rows[route]))}"
    )
