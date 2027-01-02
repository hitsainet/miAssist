"""The release bar, v1 and v2 (FR-008.13, FR-008.14, FR-008.22; FTID 008 §6).

v2 judges ``success`` and ``first_useful_active`` by the Wilson lower bound over the first ``n``
valid runs. The operator's approval of each criterion is recorded in the bar itself, bound to the
criterion's value by a digest of its canonical JSON, so editing a criterion makes it provisional
again. The digest is taken of the LOADED value, never the YAML text (T9: ``0.80`` reloads as
``0.8``). A v1 bar is still validated and read, only to label old reports; it is never judged."""

from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Mapping
from functools import cache
from pathlib import Path
from typing import Any

import jsonschema
import yaml

from miassist_eval import classes
from miassist_eval.schemas import SCHEMA_DIR

V1 = "miassist.eval-bar/v1"
V2 = "miassist.eval-bar/v2"
#: The four things the operator approves, in the order the report shows them.
CRITERIA = ("success", "first_useful_active", "calls_reduction", "cells")

Bar = dict[str, Any]
BarView = Mapping[str, Any]


@cache
def _schema(schema_id: str) -> dict[str, Any]:
    name = {V1: "bar-v1.json", V2: "bar-v2.json"}[schema_id]
    loaded: dict[str, Any] = json.loads((SCHEMA_DIR / name).read_text())
    return loaded


def errors(doc: Any) -> list[str]:
    schema_id = doc.get("schema") if isinstance(doc, dict) else None
    if schema_id not in (V1, V2):
        return [f"schema: not {V1} or {V2}: {schema_id!r}"]
    validator = jsonschema.Draft202012Validator(_schema(schema_id))
    return [
        f"{'/'.join(str(p) for p in e.absolute_path) or '<root>'}: {e.message[:200]}"
        for e in validator.iter_errors(doc)
    ]


def check(doc: Any) -> Bar:
    """Validate a bar document; ``bar_invalid`` on any schema error and ``bar_not_approved`` for a
    confirmed v2 bar missing a matching approval (a rule JSON Schema cannot express)."""
    found = errors(doc)
    if found:
        raise classes.Refusal(classes.BAR_INVALID, "; ".join(found[:5]))
    if doc["schema"] == V2 and doc["status"] == "confirmed" and provisional(doc):
        raise classes.Refusal(classes.BAR_NOT_APPROVED, ", ".join(provisional(doc)))
    bar: Bar = doc
    return bar


def load(path: Path) -> Bar:
    return check(yaml.safe_load(Path(path).read_text()))


def criterion_value(bar: BarView, criterion: str) -> Any:
    return bar["cells"] if criterion == "cells" else bar["criteria"][criterion]


def criterion_digest(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def approved(bar: BarView, criterion: str) -> dict[str, Any] | None:
    """The last approval of ``criterion`` whose digest matches its current value."""
    digest = criterion_digest(criterion_value(bar, criterion))
    match = [
        a
        for a in bar.get("approvals", [])
        if a.get("criterion") == criterion and a.get("criterion_sha256") == digest
    ]
    return match[-1] if match else None


def provisional(bar: BarView) -> list[str]:
    return [c for c in CRITERIA if approved(bar, c) is None]


def status_of(bar: BarView, criterion: str) -> str:
    a = approved(bar, criterion)
    return f"approved by {a['approved_by']} on {a['approved_on']}" if a else "provisional"


def approve(bar: Bar, criterion: str, *, by: str, words: str, on: str) -> Bar:
    """A copy of ``bar`` with one approval appended (FR-008.14). Run only on the operator's words."""
    if criterion not in CRITERIA:
        raise classes.Refusal(classes.BAR_INVALID, f"unknown criterion {criterion!r}")
    new: Bar = copy.deepcopy(bar)
    new.setdefault("approvals", []).append(
        {
            "criterion": criterion,
            "criterion_sha256": criterion_digest(criterion_value(new, criterion)),
            "approved_by": by,
            "approved_on": on,
            "words": words,
        }
    )
    return new
