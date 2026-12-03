"""The fields miAssist reads from an excluded JSON attachment are the producer's (ENH-013 006-2).

``answer_contracts.ATTACHMENT_READS`` names, per route a vendored contract excludes as a JSON
attachment, the fields miAssist reads and the keys of their items; a fake is held to exactly those
(``answer_contracts.attachment_shape``). The contract types none of them, so this builds the
document with the producer's own code, in its own interpreter, from a ``git archive`` of the commit
miAssist's snapshot of it is pinned at (nothing is written in the sibling), and requires each read
field and item key to be in what that code writes.

- miDataworks ``GET /api/v1/versions/{version_id}/manifest``: the stored bytes are
  ``services/manifest.build_manifest``'s document (``FIELDS``); its ``sources`` are
  ``services/version_finalize.transitive_sources``' entries, built here from one source input and
  one version input through a stub session (only ``get`` is called); ``inputs`` are the build
  request's inputs, passed through.

Skips loudly when the producer is absent; fails under ``MIASSIST_REQUIRE_CROSS_REPO_CHECKS=1`` or
``MISTUDIO_REQUIRE_CROSS_REPO_CHECKS=1``.
"""

from __future__ import annotations

import json
import os
import subprocess

import pytest
from scripts import snapshot_openapi as snap

from tests.support import answer_contracts as ac
from tests.support import response_shapes as rs
from tests.support import siblings

pytestmark = pytest.mark.cross_repo
MANIFEST = "GET /api/v1/versions/{version_id}/manifest"

READ_MANIFEST = r"""
import json, os, sys
from types import SimpleNamespace
sys.path.insert(0, ".")
from cryptography.fernet import Fernet
os.environ.setdefault("SETTINGS_ENCRYPTION_KEY", Fernet.generate_key().decode())
from src.models.source import Source
from src.models.version import Version
from src.services.manifest import FIELDS
from src.services.version_finalize import transitive_sources

source = SimpleNamespace(
    id="src_a", kind="hf", display_name="a", repo_id="o/a", config=None, resolved_commit="c",
    content_hash="h", licence_raw=None, licence_display=None, licence_origin=None,
)
parent = SimpleNamespace(manifest=json.dumps({"sources": [{"source_id": "src_b", "kind": "hf"}]}))

class Session:
    def get(self, model, key):
        return {(Source, "src_a"): source, (Version, "ver_p"): parent}[(model, key)]

inputs = [{"kind": "source", "source_id": "src_a"}, {"kind": "version", "version_id": "ver_p"}]
found = transitive_sources(Session(), inputs)
sys.stdout.write("\n@@MANIFEST@@" + json.dumps({
    "fields": list(FIELDS),
    "sources": [sorted(entry) for entry in found],
}))
"""


def test_the_manifest_reads_are_what_midataworks_writes() -> None:
    reads = ac.ATTACHMENT_READS["midataworks"][MANIFEST]
    root = siblings.require_root(siblings.MIDATAWORKS, "the manifest's fields cannot be read")
    commit = str(rs.snapshot("midataworks")["commit"])
    tree, _ = snap.export(snap.RECIPES["midataworks"]["folder"], commit, repo=root)
    done = subprocess.run(
        [str(snap.interpreter("midataworks", root)), "-B", "-c", READ_MANIFEST],
        cwd=tree / snap.RECIPES["midataworks"]["cwd"],
        env={**os.environ, **snap.IMPORT_ENV, "DATA_DIR": str(tree / ".manifest-data")},
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert "@@MANIFEST@@" in done.stdout, f"miDataworks at {commit}: {done.stderr[-2000:]}"
    written = json.loads(done.stdout.split("@@MANIFEST@@", 1)[1])
    assert set(reads) <= set(
        written["fields"]
    ), f"miDataworks at {commit} writes {written['fields']}; miAssist reads {sorted(reads)}"
    assert len(written["sources"]) == 2, "both inputs reached a source (the probe ran)"
    for keys in written["sources"]:
        assert set(reads["sources"]) <= set(keys), f"a manifest source carries {keys}"
    assert reads["inputs"] == (), "inputs are the request's own; miAssist names no key for them"


def test_each_attachment_is_still_excluded_as_json() -> None:
    """The contract still excludes each route as a JSON attachment (``attachment_shape`` refuses
    otherwise): run here too so the cross-repo pass names the route when it changes."""
    for app, routes in ac.ATTACHMENT_READS.items():
        for route in routes:
            method, template = route.split(" ", 1)
            assert ac.attachment_shape(app, method, template, 200) is not None, route
