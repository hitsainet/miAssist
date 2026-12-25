"""Sweep ladders (005 FPRD FR-005.11; 008 FR-008.6 and Q5, FTID section 3). Pure.

The default ladder is sign x ``FRACTIONS`` x the feature's own ``max_activation`` (unit
``max_activation_fraction``: NOT a relative push, ENH-018 findings F9); the gentle one uses
``GENTLE``. A missing or non-positive ``max_activation`` is not a real scale: ``NoRealMaxActivation``.
When the feature answer carries miWorkbench 057's ``steering_scale`` (FR-057.44) with a finite,
positive ``residual_norm_reference`` and ``decoder_norm``, the ladder is relative instead: sign x
``R`` x (residual norm / decoder norm), unit ``relative_push`` (008 FTASKS 5.4). The relative push a
strength gave is miWorkbench's returned value; miAssist never recomputes it.

Every ladder, the caller's included, goes through ``clean_ladder``: three significant figures
(``sig3``, the same rounding the save and the combined check use, trap T6), capped at |300|
(miWorkbench's ``ProfileMember.strength`` bound), zeros and repeats dropped, sorted by size. A
ladder that mixes signs, or keeps fewer than two values, is refused.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any, Final, Literal

#: The relative ladder: fractions of the residual stream's own norm (008 FTID section 3).
R: Final = (0.025, 0.05, 0.1, 0.2, 0.4)
GENTLE_R: Final = (0.005, 0.01, 0.015, 0.025)
FRACTIONS: Final = (0.05, 0.10, 0.15, 0.25, 0.40)
GENTLE: Final = (0.01, 0.02, 0.03, 0.05)
CAP: Final = 300.0
MIN_RUNGS: Final = 2


class NoRealMaxActivation(ValueError):
    """The feature reports no usable ``max_activation``."""


class LadderRefused(ValueError):
    """A ladder that cannot be swept: ``strengths_mixed_sign`` or ``no_usable_ladder``."""

    def __init__(self, code: Literal["strengths_mixed_sign", "no_usable_ladder"]) -> None:
        super().__init__(code)
        self.code = code


def sig3(x: float) -> float:
    return float(f"{x:.3g}")


def _scale(max_activation: Any) -> float:
    if (
        not isinstance(max_activation, int | float)
        or isinstance(max_activation, bool)
        or max_activation <= 0
    ):
        raise NoRealMaxActivation(str(max_activation))
    return float(max_activation)


def clean_ladder(values: Sequence[float]) -> list[float]:
    out: list[float] = []
    for raw in values:
        v = max(-CAP, min(CAP, sig3(float(raw))))
        if v == 0 or v in out:
            continue
        out.append(v)
    if any(v > 0 for v in out) and any(v < 0 for v in out):
        raise LadderRefused("strengths_mixed_sign")
    if len(out) < MIN_RUNGS:
        raise LadderRefused("no_usable_ladder")
    return sorted(out, key=abs)


def _positive(x: Any) -> float | None:
    if not isinstance(x, int | float) or isinstance(x, bool):
        return None
    x = float(x)
    return x if math.isfinite(x) and x > 0 else None


def scale_of(facts: Mapping[str, Any]) -> float | None:
    """residual norm / decoder norm from ``steering_scale``, or None when either is not finite and
    positive (a pre-057 extraction answers ``residual_norm_reference: null``)."""
    block = facts.get("steering_scale")
    if not isinstance(block, Mapping):
        return None
    h = _positive(block.get("residual_norm_reference"))
    d = _positive(block.get("decoder_norm"))
    if h is None or d is None:
        return None
    scale = h / d
    return scale if math.isfinite(scale) and scale > 0 else None


def ladder(
    facts: Mapping[str, Any], direction: str, *, gentle: bool = False
) -> tuple[list[float], str]:
    """(values, unit) for the feature: relative when ``scale_of`` answers, else the fallback;
    ``NoRealMaxActivation`` when neither scale is real."""
    sign = -1.0 if direction == "less" else 1.0
    rel = scale_of(facts)
    if rel is not None:
        fractions = GENTLE_R if gentle else R
        return clean_ladder([sign * r * rel for r in fractions]), "relative_push"
    scale = _scale(facts.get("max_activation"))
    fractions = GENTLE if gentle else FRACTIONS
    return clean_ladder([sign * f * scale for f in fractions]), "max_activation_fraction"
