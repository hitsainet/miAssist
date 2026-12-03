"""Sibling answer shapes from their published contracts (ENH-013 feature 006; FTDD §6.2, FTID §3.1).

Each sibling publishes ``docs/schemas/<app>-answers-v1.json``: every typed answer of its routes,
keyed ``responses["<METHOD> <path>"]["<status>"]``, with ``$defs``, ``excluded`` (routes that answer
no JSON), ``errors`` (the error envelopes) and ``external`` (document schemas it references by
``$id``). miAssist copies it byte-identical (MA1) and reads that app's answer shapes from it once the
app's state here is ``vendored`` (MA4). Since 006-4 (2026-11-28) all four apps are ``vendored``
and the hand records are gone (FR-006.12): the hand-record file, its overlays and their writer were
removed, and ``tests/contract/test_hand_records.py`` holds their absence.

- ``ANSWER_SOURCES`` is the per-app state, ``vendored`` for every app (FTASKS 6.7: no other state).
- ``Contract`` reads one document: an entry, its ``$ref`` form (for ``response_shapes.check`` with
  ``resources``), its inlined form (for ``example``, ``fill`` and the checks the fakes run), the
  error envelopes and the external ``$id``s, each resolved to an open object (AT3).
- ``strict_form`` is MA2: objects with named properties closed and maps left open, by PRE-006's
  ``response_shapes.strict`` (the one closing rule, so a fake is held to one standard whatever
  the source of its shape); ``required`` is the contract's own and is never widened; a
  history-form definition (``<Name>__history``, miServer TD14) is read with no ``required``.

The module imports nothing from ``miassist`` or ``tests`` at import time (``response_shapes`` only
inside ``strict_form`` and ``check``), so ``eval/tests/unit/test_contract_reader_parity.py`` can
load it by path in the evaluation environment, which holds no server package.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final, Literal

ROOT = Path(__file__).resolve().parents[2]
APPS: Final = ("miserver", "midataworks", "miworkbench", "miforge")
State = Literal["vendored"]

#: Each app's answer source (MA4). 006-1 flipped miServer, 006-2 miDataworks, 006-3 miWorkbench and
#: 006-4 miForge; ``tests/contract/test_answer_contracts.py`` holds each state to its files.
ANSWER_SOURCES: dict[str, State] = {
    "miserver": "vendored",
    "midataworks": "vendored",
    "miworkbench": "vendored",
    "miforge": "vendored",
}
#: The ``errors`` envelope that answers a refusal of each app's route (FR-006.7, MA3), by path:
#: miServer answers ``/v1/`` (OpenAI-compatible) routes with ``openai`` and every other route with
#: ``management``; miDataworks names one, ``app``. miWorkbench publishes ``http`` (FastAPI's
#: ``HTTPException`` envelope, ``detail`` a string, object or list: every refusal, its gate's 409s
#: and 422s included) and ``validation`` (the request-validation 422, a ``detail`` list, which the
#: ``http`` envelope also admits); miAssist's fakes send its refusals, so ``http`` (006-3).
#: miForge publishes one, ``app`` (006-4).
ERROR_ENVELOPES: Final[dict[str, tuple[tuple[str, str], ...]]] = {
    "miserver": (("/v1/", "openai"), ("/", "management")),
    "midataworks": (("/", "app"),),
    "miworkbench": (("/", "http"),),
    "miforge": (("/", "app"),),
}
#: The vendored file of each app (MA1); miForge's chain (021) set ``miforge-answers-v1.json``.
FILES: Final = {app: f"{app}-answers-v1.json" for app in APPS}
#: The producer's digest rule (miServer ``contract_tools.content_digest``, FR-044.18): sha256 of the
#: rendered document without these two keys. Restated here; no sibling code is imported.
UNDIGESTED: Final = ("revision", "content_sha256")
DEFS: Final = "#/$defs/"
#: A ``responses`` entry's statuses; its other keys (``x-approval-action``, ``x-variants``) are notes.
STATUS: Final = re.compile(r"^[1-5][0-9][0-9]$")
#: A definition that is a recorded result's history form (miServer TD14): an old approval's
#: ``result`` was stored when the model had fewer fields, so none of its fields is required.
HISTORY: Final = re.compile(r"__history$")
#: An external document schema, read as an open object (AT3): miAssist vendors none of them.
OPEN: Final[dict[str, Any]] = {"type": "object"}
#: Routes a vendored app's contract lists as ``excluded`` although they answer JSON (an attachment:
#: stored bytes the producer serves unchanged and does not type), which miAssist reads anyway. Each
#: names only the fields miAssist reads, ``{field: keys every item of that list carries}``, so a
#: fake is held to them and to nothing else (an open object, open items). The contract must still
#: list the route ``excluded`` with media type ``application/json`` (``attachment_shape`` refuses
#: otherwise), and ``tests/cross_repo/test_attachment_reads_live.py`` holds each field to the
#: producer's own code at the pinned commit. Added 2026-11-28 (006-2, train M-2): miDataworks'
#: contract excludes ``GET /api/v1/versions/{version_id}/manifest`` ("attachment: the stored
#: manifest bytes"), the lineage screen's read (``adapters/midataworks.check_version_sources``).
ATTACHMENT_READS: Final[dict[str, dict[str, dict[str, tuple[str, ...]]]]] = {
    "midataworks": {
        "GET /api/v1/versions/{version_id}/manifest": {"sources": ("source_id",), "inputs": ()},
    },
}
#: Routes miAssist calls that a vendored app's contract lists under ``not_covered``: their shape is
#: the OpenAPI snapshot's response model, taken at the contract's own commit (FR-006.2), as SENT.
#: Each entry says why; ``not_covered_shape`` refuses one the contract covers (then it is read from
#: the contract and the entry goes). Added 2026-11-28 (006-3, train M-2) for miWorkbench's
#: ``GET /api/v1/mcp/approvals`` and ``GET /api/v1/probe-monitors/datasets``; both entries went on
#: 2026-11-29 (train M-3), when miWorkbench's revision 3 (W-3, f50707490) covered them, reading
#: miAssist's live registry. Empty now; the rule and its refusal stay for the next such read.
NOT_COVERED_READS: Final[dict[str, dict[str, str]]] = {}


class ContractError(ValueError):
    """A vendored copy that is not a contract, or not the bytes its producer digested."""


#: A vendored contract's row in ``docs/schemas/README.md`` says "copied at <commit>, revision <n>".
COPIED: Final = re.compile(r"copied at ([0-9a-f]{7,40}), revision (\d+)")


def readme_row(file: str, readme: Path | None = None) -> str:
    text = (readme or schemas_dir() / "README.md").read_text()
    rows = [line for line in text.splitlines() if line.startswith(f"| `{file}` |")]
    if len(rows) != 1:
        raise ContractError(f"docs/schemas/README.md has {len(rows)} rows for {file}")
    return rows[0]


def copied(row: str) -> tuple[str, int]:
    """``(commit, revision)`` a README row names."""
    found = COPIED.search(row)
    if not found:
        raise ContractError(f"the row does not say 'copied at <commit>, revision <n>': {row}")
    return found.group(1), int(found.group(2))


def schemas_dir() -> Path:
    return Path(os.environ.get("MIASSIST_ANSWER_CONTRACTS_DIR", ROOT / "docs" / "schemas"))


def path(app: str) -> Path:
    return schemas_dir() / FILES[app]


def vendored(app: str) -> bool:
    return ANSWER_SOURCES.get(app) == "vendored"


def render(doc: Mapping[str, Any]) -> str:
    """The producer's committed byte form (miServer ``contract_tools.render``)."""
    return json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def content_digest(doc: Mapping[str, Any]) -> str:
    body = {k: v for k, v in doc.items() if k not in UNDIGESTED}
    return hashlib.sha256(render(body).encode("utf-8")).hexdigest()


def key(method: str, template: str) -> str:
    return f"{method.upper()} {template}"


def escape(part: str) -> str:
    """One JSON Pointer reference part (RFC 6901): ``~`` as ``~0``, ``/`` as ``~1``."""
    return part.replace("~", "~0").replace("/", "~1")


def checked(app: str, doc: Any, where: str = "") -> dict[str, Any]:
    """``doc`` if it is ``app``'s contract with the digest its producer wrote, else ContractError."""
    where = where or app
    if not isinstance(doc, dict):
        raise ContractError(f"{where}: not a JSON object")
    kind = f"{app}.answer-contract/v1"
    if doc.get("kind") != kind:
        raise ContractError(f"{where}: kind {doc.get('kind')!r}, expected {kind!r}")
    for name, kind_of in (("$id", str), ("responses", dict), ("$defs", dict)):
        if not isinstance(doc.get(name), kind_of):
            raise ContractError(f"{where}: {name} is not a {kind_of.__name__}")
    digest = content_digest(doc)
    if doc.get("content_sha256") != digest:
        raise ContractError(
            f"{where}: content_sha256 {doc.get('content_sha256')!r} but the content digests to "
            f"{digest!r}: the copy was edited or damaged (copy it again, never edit it)"
        )
    return doc


def history_open(node: Any) -> Any:
    """``node`` with no ``required`` anywhere in it: a history-form definition as it is read."""
    if isinstance(node, list):
        return [history_open(v) for v in node]
    if not isinstance(node, dict):
        return node
    return {
        k: history_open(v) for k, v in node.items() if not (k == "required" and isinstance(v, list))
    }


def strict_form(schema: Any) -> Any:
    """MA2's strict form of an inlined contract schema (FTDD §6.2 step 3) by PRE-006's closing rule
    (``response_shapes.strict``), so a fake is held to one standard whatever its shape's source.
    ``required`` is the contract's own and is never widened. The history rule is applied where a
    definition is read (``Contract.definition``), since an inlined schema no longer names it."""
    from tests.support import response_shapes as rs

    return rs.strict(schema)


def _refs(node: Any) -> set[str]:
    """Every ``$ref`` string in ``node``."""
    if isinstance(node, list):
        return {r for v in node for r in _refs(v)}
    if not isinstance(node, dict):
        return set()
    found = {node["$ref"]} if isinstance(node.get("$ref"), str) else set()
    return found | {r for v in node.values() for r in _refs(v)}


class Contract:
    """One app's answer contract."""

    def __init__(self, app: str, doc: Mapping[str, Any]) -> None:
        self.app = app
        self.doc: dict[str, Any] = dict(doc)
        self.id: str = str(self.doc["$id"])
        self.defs: dict[str, Any] = dict(self.doc.get("$defs") or {})
        self.responses: dict[str, Any] = dict(self.doc.get("responses") or {})
        self.excluded: dict[str, Any] = dict(self.doc.get("excluded") or {})
        self.errors: dict[str, Any] = dict(self.doc.get("errors") or {})
        self.external: dict[str, Any] = dict(self.doc.get("external") or {})

    # -- lookups ------------------------------------------------------------------------------

    def statuses(self, method: str, template: str) -> list[str]:
        return sorted(s for s in self.responses.get(key(method, template), {}) if STATUS.match(s))

    def entry(self, method: str, template: str, status: int | str) -> Any:
        """The contract's raw schema, or None when the route is ``excluded`` (it answers no JSON:
        a fake answering it with JSON is inventing it) or the contract has no such answer."""
        route = key(method, template)
        if route in self.excluded:
            return None
        found = self.responses.get(route, {})
        status = str(status)
        return found.get(status) if STATUS.match(status) else None

    def schema_for(self, method: str, template: str, status: int | str) -> dict[str, Any] | None:
        """The answer as a ``$ref`` into the contract, for ``response_shapes.check`` with
        ``resources=self.resources()``; None as ``entry``."""
        if self.entry(method, template, status) is None:
            return None
        pointer = f"/responses/{escape(key(method, template))}/{status}"
        return {"$ref": f"{self.id}#{pointer}"}

    def resources(self) -> dict[str, Any]:
        """The documents a ``$ref`` form resolves through: this contract under its ``$id`` (history
        rule applied; ``check`` closes it) and each external ``$id`` as an open object (AT3)."""
        found: dict[str, Any] = {uri: dict(OPEN) for uri in self.external}
        for ref in sorted(_refs(self.doc)):
            base, _, fragment = ref.partition("#")
            if base in found and fragment:
                # each part the contract names, as any value, under an open root
                found[base]["additionalProperties"] = True
                node = found[base]
                parts = [p.replace("~1", "/").replace("~0", "~") for p in fragment.split("/")[1:]]
                for part in parts[:-1]:
                    node = node.setdefault(part, {})
                node[parts[-1]] = {}
        found[self.id] = {**self.doc, "$defs": {n: self.definition(n) for n in self.defs}}
        return found

    # -- the inlined form ---------------------------------------------------------------------

    def inline(self, node: Any) -> Any:
        """``node`` with every ``#/$defs/`` reference inlined (siblings of a ``$ref`` merged over
        its target, as ``eval``'s reader does) and every
        external reference an open object. A definition that refers back to itself keeps a local
        ``$ref``, and the definitions it needs are carried under the result's own ``$defs``."""
        carried: dict[str, Any] = {}
        out = self._inline(node, (), carried)
        if carried and isinstance(out, dict):
            out = {**out, "$defs": {**out.get("$defs", {}), **carried}}
        return out

    def _inline(self, node: Any, stack: tuple[str, ...], carried: dict[str, Any]) -> Any:
        if isinstance(node, list):
            return [self._inline(v, stack, carried) for v in node]
        if not isinstance(node, dict):
            return node
        ref = node.get("$ref")
        if isinstance(ref, str):
            siblings = {k: self._inline(v, stack, carried) for k, v in node.items() if k != "$ref"}
            if ref.startswith(DEFS):
                name = ref[len(DEFS) :]
                if name not in self.defs:
                    raise ContractError(f"{self.app}: {ref} names no definition")
                if name in stack:
                    if name not in carried:
                        carried[name] = {}
                        carried[name] = self._inline(self.definition(name), (name,), carried)
                    return {"$ref": ref, **siblings}
                target = self._inline(self.definition(name), (*stack, name), carried)
                return {**target, **siblings} if isinstance(target, dict) else target
            base, _, fragment = ref.partition("#")
            if base in self.external:
                # A whole external document is an open object; a part of one
                # (``<$id>#/$defs/X``, miForge since 021) is any value (AT3).
                return {**({} if fragment else OPEN), **siblings}
            raise ContractError(f"{self.app}: {ref} is neither a definition nor an external $id")
        return {k: self._inline(v, stack, carried) for k, v in node.items()}

    def definition(self, name: str) -> Any:
        """``$defs[name]`` as it is read: a history-form definition keeps no ``required``."""
        target = self.defs[name]
        return history_open(target) if HISTORY.search(name) else target

    def inlined(self, method: str, template: str, status: int | str) -> Any:
        """The answer's schema inlined, before the strict form (what ``eval`` reads, AT2)."""
        found = self.entry(method, template, status)
        return None if found is None else self.inline(found)

    def resolved(self, method: str, template: str, status: int | str) -> Any:
        """The answer's schema inlined and in its strict form: what a fake is checked against and
        what ``example`` and ``fill`` build from."""
        found = self.inlined(method, template, status)
        return None if found is None else strict_form(found)

    def error_schema(self, which: str) -> Any:
        """``errors[which]`` (``management``, ``openai``, ``app``...), inlined and strict."""
        if which not in self.errors:
            raise KeyError(f"{self.app}'s contract names no {which!r} error envelope")
        return strict_form(self.inline(self.errors[which]))


#: The loaded contracts, by app (tests put synthetic ones here with ``monkeypatch.setitem``).
LOADED: dict[str, Contract] = {}


def load(app: str) -> dict[str, Any]:
    """``app``'s vendored copy, its kind and digest checked."""
    file = path(app)
    if not file.is_file():
        raise ContractError(f"{app} is {ANSWER_SOURCES.get(app)!r} but {file} does not exist")
    return checked(app, json.loads(file.read_text()), str(file))


def contract(app: str) -> Contract:
    if app not in LOADED:
        LOADED[app] = Contract(app, load(app))
    return LOADED[app]


def schema_for(app: str, method: str, template: str, status: int | str) -> dict[str, Any] | None:
    return contract(app).schema_for(method, template, status)


def attachment_shape(app: str, method: str, template: str, status: int | str) -> Any:
    """The shape of an ``ATTACHMENT_READS`` route's 200: an open object with the fields miAssist
    reads (each a list of open objects carrying the named keys as strings); None for any other
    route or status. ContractError when the contract no longer excludes the route as a JSON
    attachment: then the contract types it (or it is gone), and the entry must go."""
    reads = ATTACHMENT_READS.get(app, {}).get(key(method, template))
    if reads is None or str(status) != "200":
        return None
    excluded = contract(app).excluded.get(key(method, template))
    if not isinstance(excluded, Mapping) or excluded.get("media_type") != "application/json":
        raise ContractError(
            f"{app} {key(method, template)} is in ATTACHMENT_READS but its contract does not "
            f"exclude it as a JSON attachment ({excluded!r}): read it from the contract"
        )
    return strict_form(
        {
            "type": "object",
            "additionalProperties": True,
            "required": sorted(reads),
            "properties": {
                field: {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": True,
                        "required": list(keys),
                        "properties": {k: {"type": "string"} for k in keys},
                    },
                }
                for field, keys in reads.items()
            },
        }
    )


def not_covered_shape(app: str, method: str, template: str, status: int | str) -> Any:
    """The OpenAPI snapshot's response model, as sent, of a ``NOT_COVERED_READS`` route; None for
    any other route. ContractError when the contract covers the route (or no longer lists it)."""
    if key(method, template) not in NOT_COVERED_READS.get(app, {}):
        return None
    if key(method, template) not in (contract(app).doc.get("not_covered") or {}):
        raise ContractError(
            f"{app} {key(method, template)} is in NOT_COVERED_READS but its contract does not list "
            "it as not covered: read it from the contract and drop the entry"
        )
    from tests.support import response_shapes as rs

    found = rs.openapi_schema(app, method, template, status)
    return strict_form(rs.all_required(found)) if rs.concrete(found) else None


def resolved(app: str, method: str, template: str, status: int | str) -> Any:
    """The contract's answer, inlined and strict; for an ``ATTACHMENT_READS`` route the fields
    miAssist reads (``attachment_shape``)."""
    found = contract(app).resolved(method, template, status)
    return found if found is not None else attachment_shape(app, method, template, status)


def error_schema(app: str, which: str) -> Any:
    return contract(app).error_schema(which)


def envelope_for(app: str, template: str) -> str:
    """Which ``errors`` envelope answers a refusal of ``template`` (``ERROR_ENVELOPES``)."""
    for prefix, which in ERROR_ENVELOPES.get(app, ()):
        if template.startswith(prefix):
            return which
    raise KeyError(f"no error envelope is named for {app} {template} (ERROR_ENVELOPES)")


def refusal(app: str, method: str, template: str, status: int | str) -> Any:
    """The shape of a 4xx or 5xx answer: the route's own entry where the contract has one, else
    the envelope ``envelope_for`` names."""
    found = contract(app).resolved(method, template, status)
    return found if found is not None else error_schema(app, envelope_for(app, template))


def check(app: str, method: str, template: str, status: int | str, value: Any) -> list[str]:
    """``value`` checked through the contract's ``$ref`` form and registry (no inlining)."""
    from tests.support import response_shapes as rs

    found = schema_for(app, method, template, status)
    if found is None:
        return [f"$: {app}'s contract has no {status} answer for {key(method, template)}"]
    return rs.check(found, value, resources=contract(app).resources())
