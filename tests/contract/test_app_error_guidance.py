"""The ``miworkbench.<code>`` guidance keys name codes miWorkbench sends (006 FTASKS 5.6a; train M-4).

``src/miassist/guidance/app_errors.yaml`` keys a fix line on ``<app>.<code>``. For miWorkbench that
code is the ``detail.code`` of an error answer (``results/app_answers.py``). Until train W-4,
miWorkbench published no list of its codes, so a key for a code it never sends would simply never
match, and nothing would notice (5.6a stayed blocked from M-2 to M-3).

W-4 published ``docs/schemas/miworkbench-error-codes-v1.json`` (``miworkbench.error-codes/v1``,
decision WB-ERROR-CODES-DOC, 2026-11-29). miAssist vendors it byte for byte
(``tests/contract/schema_ownership.py``; the copy is pinned to miWorkbench by
``tests/cross_repo/test_error_codes_document_live.py``). This test reads the keys from the guidance
as production loads it (``Guidance().app_errors``) and requires:
- every ``miworkbench.<code>`` key to be one of the document's ``codes`` (and of ``$defs.code.enum``),
  except ``invalid_body``;
- ``invalid_body``, miAssist's own name for miWorkbench's uncoded 422 (FastAPI's list ``detail``),
  to be ABSENT from the document, so a miWorkbench code of that name is noticed (W-4 §6.3);
- the miWorkbench code vectors (``tests/fixtures/error_code_vectors.json``) and the ``detail.code``
  rows of ``ERROR_CODES_RELIED_ON`` to name registered codes too, at a status the code is sent with.

The copy must also be what miWorkbench digested (its ``content_sha256``), and its README row must
name the commit miAssist's miWorkbench snapshot is pinned at (one producer commit for every pin).
"""

from __future__ import annotations

import json
import shutil
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Any

import pytest
import yaml

from miassist.guidance.loader import Guidance
from tests.support import answer_contracts as ac
from tests.support import response_shapes as rs
from tests.support.error_codes import ERROR_CODES_RELIED_ON

ROOT = Path(__file__).resolve().parents[2]
FILE = "miworkbench-error-codes-v1.json"
KIND = "miworkbench.error-codes/v1"
ID = "https://hitsai.net/schemas/" + FILE
PREFIX = "miworkbench."
#: miAssist's own miWorkbench code: no miWorkbench route sends it, and the document must not list it.
MIASSIST_OWN = frozenset({"invalid_body"})
VECTORS = ROOT / "tests" / "fixtures" / "error_code_vectors.json"


def document_path() -> Path:
    return ac.schemas_dir() / FILE


@cache
def document() -> dict[str, Any]:
    doc: dict[str, Any] = json.loads(document_path().read_text(encoding="utf-8"))
    return doc


def registered(doc: dict[str, Any]) -> dict[str, Any]:
    """The document's codes: ``codes`` and ``$defs.code.enum`` must name the same set."""
    codes: dict[str, Any] = doc["codes"]
    enum = set(doc["$defs"]["code"]["enum"])
    assert codes and set(codes) == enum, "codes and $defs.code.enum name different codes"
    return codes


def guidance_codes(guidance: Guidance | None = None) -> set[str]:
    """The ``<code>`` of every ``miworkbench.<code>`` key production's guidance loads."""
    loaded = guidance if guidance is not None else Guidance()
    return {key.removeprefix(PREFIX) for key in loaded.app_errors.errors if key.startswith(PREFIX)}


def unregistered(keys: set[str], doc: dict[str, Any]) -> list[str]:
    """What is wrong with ``keys`` against ``doc`` (empty: every key is held)."""
    codes = registered(doc)
    wrong = [
        f"{PREFIX}{k} is not a miWorkbench code" for k in sorted(keys - MIASSIST_OWN - set(codes))
    ]
    wrong += [
        f"{PREFIX}{k} is miAssist's own, yet miWorkbench registers it"
        for k in sorted(MIASSIST_OWN & set(codes))
    ]
    return wrong


def test_the_copy_is_the_document_miworkbench_digested() -> None:
    raw = document_path().read_text(encoding="utf-8")
    doc = document()
    assert doc["kind"] == KIND and doc["$id"] == ID
    assert raw == ac.render(doc), "the copy is not in the producer's byte form; copy it again"
    assert doc["content_sha256"] == ac.content_digest(
        doc
    ), "the copy is not what miWorkbench digested"


def test_the_readme_row_names_the_snapshots_commit() -> None:
    commit, revision = ac.copied(ac.readme_row(FILE))
    assert commit == str(rs.snapshot("miworkbench")["commit"])
    assert revision == document()["revision"]


def test_the_guidance_keys_are_miworkbench_codes() -> None:
    keys = guidance_codes()
    assert keys - MIASSIST_OWN, "the guidance has no miworkbench.<code> key: the read found nothing"
    assert unregistered(keys, document()) == []


def test_the_read_is_what_a_guidance_loads(tmp_path: Path) -> None:
    """``guidance_codes`` reads the keys a ``Guidance`` loads from its files: a key planted in a
    copy of production's guidance files is seen there and refused, and the default read is the
    copy's set without it. A fixed set that names ``invalid_body`` passed every other test here
    (control E-5b, train M-4 review, 2026-11-30 ET)."""
    production = Path(str(resources.files("miassist.guidance")))
    copy = tmp_path / "guidance"
    shutil.copytree(production, copy, ignore=shutil.ignore_patterns("__pycache__", "*.py"))
    errors = copy / "app_errors.yaml"
    data = yaml.safe_load(errors.read_text(encoding="utf-8"))
    data["errors"][PREFIX + "zz_planted_by_this_test"] = {"fix": "a planted line"}
    errors.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    planted = guidance_codes(Guidance(copy))
    assert "zz_planted_by_this_test" in planted
    assert unregistered(planted, document()) == [
        f"{PREFIX}zz_planted_by_this_test is not a miWorkbench code"
    ]
    assert guidance_codes() == planted - {"zz_planted_by_this_test"}


def test_invalid_body_is_miassists_own() -> None:
    """The one exemption is used (the guidance keys it), and the document does not list it."""
    assert MIASSIST_OWN <= guidance_codes()
    assert not MIASSIST_OWN & set(registered(document()))


@pytest.mark.parametrize(
    ("keys", "wrong"),
    [
        ({"approval_not_applicable"}, []),
        ({"approval_not_applicable", "invalid_body"}, []),
        ({"a_code_miworkbench_never_sends"}, ["miworkbench.a_code_miworkbench_never_sends"]),
    ],
    ids=["registered", "own", "unknown"],
)
def test_the_check_refuses_a_code_the_document_lacks(keys: set[str], wrong: list[str]) -> None:
    assert [w.split(" ", 1)[0] for w in unregistered(keys, document())] == wrong


def test_the_check_refuses_an_own_code_miworkbench_registers() -> None:
    doc = json.loads(json.dumps(document()))
    doc["codes"]["invalid_body"] = {"families": ["approvals"], "meaning": "m", "statuses": [422]}
    doc["$defs"]["code"]["enum"].append("invalid_body")
    assert unregistered({"invalid_body"}, doc) == [
        "miworkbench.invalid_body is miAssist's own, yet miWorkbench registers it"
    ]


def test_the_miworkbench_code_vectors_are_registered_codes() -> None:
    vectors = json.loads(VECTORS.read_text(encoding="utf-8"))["vectors"]
    codes = {v["app_code"] for v in vectors if v["app"] == "miworkbench"}
    assert codes - MIASSIST_OWN, "no miWorkbench code vector: the read found nothing"
    assert unregistered(codes, document()) == []


def test_the_relied_on_detail_codes_are_registered_at_their_status() -> None:
    codes = registered(document())
    rows = [r for r in ERROR_CODES_RELIED_ON if r.app == "miworkbench" and r.where == "detail.code"]
    assert rows, "no miWorkbench detail.code row: the read found nothing"
    for row in rows:
        assert row.code in codes, f"{row.code} is not a miWorkbench code"
        assert row.status in codes[row.code]["statuses"], (row.code, codes[row.code]["statuses"])
