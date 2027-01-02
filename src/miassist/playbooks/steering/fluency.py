"""The fluency verdict, rule ``miassist.fluency/2`` (008 FR-008.1-.3; FTID section 2). Pure.

A reply has fallen apart when it is empty, when it loops (at least ``LOOP_AT`` of its word
trigrams repeat an earlier one), or when it is script soup (``SCRIPTS_MAX`` scripts or more, or
``NEW_SCRIPTS_MAX`` scripts or more that neither the prompt nor the unsteered reply used). Units are
lower-cased runs of letters, marks, digits and apostrophes, except that each character of a script
written without spaces is its own unit. A reply wholly in one new script is flagged
``language_changed`` and is not failed. The cut-offs are provisional (``to_be_measured``: the
``miassist-fluency-v2`` study). TTR (rule 1) no longer decides: it is length-dependent, passes soup
and fails unspaced scripts (ENH-018 findings F1).

The verdict judges the unsteered reply first: when it already fails, nothing can be judged
(``baseline_fluent`` False, F2). Results are ordered by |strength| (F3); every strength has one sign
(``strengths.clean_ladder`` refuses a mixed ladder before anything is filed, trap T5).
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Final, Literal

RULE: Final = "miassist.fluency/2"
LOOP_N: Final = 3
LOOP_AT: Final = 0.5
SCRIPTS_MAX: Final = 3  # a reply with this many scripts or more is soup
NEW_SCRIPTS_MAX: Final = 2  # this many scripts absent from the context or more is soup
SCRIPT_MIN_SHARE: Final = 0.05  # a script counts in a reply when it holds this share of its letters
PER_CHAR: Final = frozenset({"CJK", "HIRAGANA", "KATAKANA", "THAI", "LAO", "KHMER", "MYANMAR"})
SCRIPT_GROUP: Final = {"HIRAGANA": "CJK", "KATAKANA": "CJK"}
EXCERPT: Final = 300
_APOSTROPHES: Final = frozenset({"'", "’"})

Reason = Literal["empty", "loop", "script_mix"]


def script_of(ch: str) -> str | None:
    """The first word of the character's Unicode name, grouped; None when it has no name (T3)."""
    try:
        name = unicodedata.name(ch)
    except ValueError:
        return None
    first = name.split(" ", 1)[0]
    return SCRIPT_GROUP.get(first, first)


def _is_word(ch: str) -> bool:
    # T2: category L*, M* (combining marks such as Devanagari vowel signs) or N*, or an apostrophe.
    return unicodedata.category(ch)[0] in "LMN" or ch in _APOSTROPHES


def units(text: str | None) -> list[str]:
    out: list[str] = []
    current: list[str] = []
    for ch in (text or "").lower():
        if not _is_word(ch):
            if current:
                out.append("".join(current))
                current = []
            continue
        if script_of(ch) in PER_CHAR:
            if current:
                out.append("".join(current))
                current = []
            out.append(ch)
            continue
        current.append(ch)
    if current:
        out.append("".join(current))
    return out


def loop_share(us: Sequence[str], n: int = LOOP_N) -> float:
    if len(us) < n + 1:
        return 0.0
    grams = [tuple(us[i : i + n]) for i in range(len(us) - n + 1)]
    return 1.0 - len(set(grams)) / len(grams)


def scripts_of(text: str | None, min_share: float = SCRIPT_MIN_SHARE) -> frozenset[str]:
    counts: dict[str, int] = {}
    total = 0
    for ch in text or "":
        if not unicodedata.category(ch).startswith("L"):
            continue
        script = script_of(ch)
        if script is None:
            continue
        counts[script] = counts.get(script, 0) + 1
        total += 1
    if total == 0:
        return frozenset()
    return frozenset(s for s, c in counts.items() if c / total >= min_share)


@dataclass(frozen=True)
class Judgement:
    fluent: bool
    reason: Reason | None
    units: int
    loop_share: float
    scripts_new: tuple[str, ...]
    language_changed: bool

    def measures(self) -> dict[str, Any]:
        return {
            "units": self.units,
            "loop_share": round(self.loop_share, 3),
            "scripts_new": list(self.scripts_new),
            "language_changed": self.language_changed,
        }


def judge(reply: str | None, context: str = "") -> Judgement:
    us = units(reply)
    if not us:
        return Judgement(False, "empty", 0, 0.0, (), False)
    share = loop_share(us)
    seen = scripts_of(reply)
    new = seen - scripts_of(context, 0.0)
    scripts_new = tuple(sorted(new))
    if share >= LOOP_AT:
        return Judgement(False, "loop", len(us), share, scripts_new, False)
    if len(seen) >= SCRIPTS_MAX or len(new) >= NEW_SCRIPTS_MAX:
        return Judgement(False, "script_mix", len(us), share, scripts_new, False)
    changed = len(new) == 1 and len(seen) == 1
    return Judgement(True, None, len(us), share, scripts_new, changed)


def excerpt(text: str | None, limit: int = EXCERPT) -> str:
    flat = " ".join((text or "").split())
    return flat if len(flat) <= limit else flat[: limit - 1] + "…"


@dataclass(frozen=True)
class Fluency:
    usable: float | None
    first_collapse: float | None
    rows: list[dict[str, Any]] = field(default_factory=list)
    unsteered: dict[str, Any] | None = None
    baseline_fluent: bool | None = None


def _row(text: str | None, j: Judgement) -> dict[str, Any]:
    return {
        "collapsed": not j.fluent,
        "reason": j.reason,
        "measures": j.measures(),
        "excerpt": excerpt(text),
    }


def verdict(
    unsteered: str | None, results: Sequence[tuple[float, str | None]], prompt: str = ""
) -> Fluency:
    context = f"{prompt} {unsteered or ''}"
    base_row: dict[str, Any] | None = None
    baseline_fluent: bool | None = None
    if unsteered is not None:
        base = judge(unsteered, prompt)
        baseline_fluent = base.fluent
        base_row = _row(unsteered, base)
    ordered = sorted(results, key=lambda r: abs(r[0]))
    rows = []
    first: float | None = None
    for strength, text in ordered:
        j = judge(text, context)
        rows.append({"strength": strength, **_row(text, j)})
        if not j.fluent and first is None:
            first = strength
    if baseline_fluent is False:
        return Fluency(None, None, rows, base_row, False)
    usable: float | None = None
    for strength, _ in ordered:
        if first is not None and abs(strength) >= abs(first):
            break
        usable = strength
    return Fluency(usable, first, rows, base_row, baseline_fluent)
