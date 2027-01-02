"""miServer's next-tool hints, mapped (001 FR-25; BR-A-1). miServer names its own tools in a
result's ``next``; miAssist never passes another server's tool names on (FR-19), so each hint maps to
a miAssist tool or to plain words from ``guidance/miserver_next.yaml``.

``refusal()`` is the relay: a miServer refusal's ``error.next`` becomes the mapped ``next_steps``
entry, or the plain words in ``fix`` (FR-25); the name itself is never passed on."""

from __future__ import annotations

import json
from functools import cache
from importlib import resources
from typing import TYPE_CHECKING, Any

import yaml

from miassist.errors import MiAssistError

if TYPE_CHECKING:
    from miassist.adapters.base import AppError


def load_hints() -> dict[str, dict[str, Any]]:
    raw = resources.files("miassist.guidance").joinpath("miserver_next.yaml").read_text()
    data: dict[str, Any] = yaml.safe_load(raw)
    hints: dict[str, dict[str, Any]] = data["hints"]
    return hints


_hints = cache(load_hints)


def next_from_hint(
    name: str, hints: dict[str, dict[str, Any]] | None = None
) -> dict[str, Any] | str:
    """A ``next_step`` (when the hint maps to a miAssist tool) or the plain words; unknown -> ""."""
    table = hints if hints is not None else _hints()
    entry = table.get(name)
    if entry is None:
        return ""
    if "tool" in entry:
        return {"tool": entry["tool"], "args": dict(entry.get("args", {})), "why": entry["words"]}
    return str(entry["words"])


def hint_name(original: str) -> str | None:
    """miServer's ``error.next`` (one tool name, ``exception_handlers.py``), or ``None``."""
    try:
        body = json.loads(original)
    except ValueError:
        return None
    error = body.get("error") if isinstance(body, dict) else None
    name = error.get("next") if isinstance(error, dict) else None
    return name if isinstance(name, str) and name else None


def refusal(answer: AppError, message: str = "") -> MiAssistError:
    """An app's refusal as miAssist's error. For miServer, ``error.next`` goes through the mapping
    (FR-25): a miAssist tool becomes the ``next`` step, plain words become the ``fix``."""
    text = answer.message or message or answer.code
    name = hint_name(answer.original) if answer.app == "miserver" else None
    mapped = next_from_hint(name) if name else ""
    if isinstance(mapped, dict):
        return MiAssistError(answer.code, text, next=[mapped])
    return MiAssistError(answer.code, text, fix=mapped)
