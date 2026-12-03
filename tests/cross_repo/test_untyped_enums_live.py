"""The producer values recorded for untyped answer fields are the producer's own (ENH-013 006-2).

``tests/support/untyped_values.py`` records, for each field a vendored contract types as a plain
string, the values the producer sends; ``tests/contract/test_answer_enums.py`` holds ``src/``'s
constants to them. This reads each one in the producer's OWN interpreter from a ``git archive`` of
the commit miAssist's snapshot of it is pinned at (nothing is written in the sibling): an enum's
values, or the ``key`` of each item of a tuple of records. A producer that adds, drops or renames a
value turns this red, and the recorded tuple (and any constant it no longer holds) is updated.

Each set is read twice: at the pinned commit, and at the sibling's own head (its ``HEAD``, or
``MIASSIST_SNAPSHOT_REF_<APP>``, as ``test_openapi_live.py`` reads it). An untyped field is the one
place a producer can add a value without changing its contract, so the byte-identity test cannot
see it; read at the pinned commit alone, a value added at the producer's head stayed green until
someone re-pinned the snapshot (train M-2 review, 2026-11-29).

Skips loudly when the producer is absent; fails under ``MIASSIST_REQUIRE_CROSS_REPO_CHECKS=1`` or
``MISTUDIO_REQUIRE_CROSS_REPO_CHECKS=1``.
"""

from __future__ import annotations

import json
import os
import subprocess
from functools import cache

import pytest
from scripts import snapshot_openapi as snap

from tests.support import response_shapes as rs
from tests.support import siblings
from tests.support.untyped_values import UNTYPED_VALUES

pytestmark = pytest.mark.cross_repo
SIBLING = {s.key: s for s in siblings.SIBLINGS}

READ = r"""
import importlib, json, os, sys
sys.path.insert(0, ".")
from cryptography.fernet import Fernet
os.environ.setdefault("SETTINGS_ENCRYPTION_KEY", Fernet.generate_key().decode())
out = {}
for dotted in json.loads(sys.argv[1]):
    module, name = dotted.rsplit(".", 1)
    found = getattr(importlib.import_module(module), name)
    out[dotted] = [
        v if isinstance(v, str) else (getattr(v, "value", None) or getattr(v, "key")) for v in found
    ]
sys.stdout.write("\n@@VALUES@@" + json.dumps(out))
"""


def head_ref(app: str) -> str:
    return os.environ.get(f"MIASSIST_SNAPSHOT_REF_{app.upper()}", "HEAD")


@cache
def produced(app: str, at: str = "pinned") -> tuple[dict[str, list[str]], str]:
    root = siblings.require_root(SIBLING[app], f"{app}'s untyped answer values cannot be read")
    commit = str(rs.snapshot(app)["commit"]) if at == "pinned" else head_ref(app)
    names = sorted(
        {where for (a, _, _), (where, real) in UNTYPED_VALUES.items() if a == app and real}
    )
    tree, _ = snap.export(snap.RECIPES[app]["folder"], commit, repo=root)
    done = subprocess.run(
        [str(snap.interpreter(app, root)), "-B", "-c", READ, json.dumps(names)],
        cwd=tree / snap.RECIPES[app]["cwd"],
        env={
            **os.environ,
            **snap.IMPORT_ENV,
            "DATA_DIR": str(tree / ".values-data"),
            "HF_HOME": str(tree / ".values-data" / "hf"),
            "HF_CACHE_DIR": str(tree / ".values-data" / "hf"),
        },
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert "@@VALUES@@" in done.stdout, f"{app} at {commit}: {done.stderr[-2000:]}"
    values: dict[str, list[str]] = json.loads(done.stdout.split("@@VALUES@@", 1)[1])
    return values, commit


@pytest.mark.parametrize("at", ["pinned", "head"])
@pytest.mark.parametrize("field", sorted(UNTYPED_VALUES), ids=lambda f: f"{f[0]}{f[2]}")
def test_each_recorded_value_set_is_the_producers(field: tuple[str, str, str], at: str) -> None:
    app = field[0]
    where, recorded = UNTYPED_VALUES[field]
    if recorded is None:
        pytest.skip(f"{app} keeps no enumerated set for {field[1]} {field[2]}: {where}")
    values, commit = produced(app, at)
    assert values[where], f"{app} at {commit}: {where} is empty (the read would pass vacuously)"
    assert tuple(values[where]) == recorded, (
        f"{app} at {commit} sends {values[where]} at {field[1]} {field[2]} ({where}); "
        f"tests/support/untyped_values.py records {list(recorded)}"
    )
