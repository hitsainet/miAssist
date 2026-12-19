"""Where every evaluation threshold comes from (008 FR-008.21; FTID section 8).

Module constants are referenced by module and attribute; bar criteria by their path in
``eval/bar.yaml``. Values are read live, never copied. ``kind`` is ``paper``, ``operator``,
``decided``, ``to_be_measured`` (with its ``experiment``) or ``not_a_gate``.
``eval/tests/unit/test_threshold_register.py`` scans ``SCANNED`` and fails on any module-level
numeric constant not registered here.
"""

from __future__ import annotations

import importlib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final, Literal

Kind = Literal["paper", "operator", "decided", "to_be_measured", "not_a_gate"]

E15: Final = "BRD E15 (Q-OP-22), 2026-12-16; bound 0.75 set by the operator the same day"
WILSON: Final = "Brown, Cai and DasGupta 2001, Eq. 4"


@dataclass(frozen=True)
class Entry:
    name: str
    kind: Kind
    source: str
    module: str | None = None
    attribute: str | None = None
    #: A path into the bar file (``criteria.success.n``) instead of a module attribute.
    bar_path: str | None = None
    experiment: str | None = None

    def value(self, bar: Mapping[str, Any] | None = None) -> Any:
        if self.bar_path is not None:
            node: Any = bar
            for part in self.bar_path.split("."):
                node = node[part]
            return node
        assert self.module and self.attribute
        return getattr(importlib.import_module(self.module), self.attribute)

    def label(self) -> str:
        if self.kind == "to_be_measured":
            return f"provisional, to be measured ({self.experiment})"
        return {
            "paper": f"from {self.source}",
            "operator": f"operator decision, {self.source}",
            "decided": f"decided, not measured ({self.source})",
            "not_a_gate": "not a gate",
        }[self.kind]


R: Final = "miassist_eval.report"
REGISTER: Final[tuple[Entry, ...]] = (
    Entry(
        "few baseline survivors",
        "to_be_measured",
        "008 FPRD 10",
        R,
        "FEW_SURVIVORS_UNDER",
        experiment="F11 sensitivity of the verdict to 2, 3, 5 survivors on baseline data",
    ),
    Entry("baseline fallback", "decided", "002 FPRD F1", R, "BASELINE_MIN_SURVIVORS"),
    Entry("low coverage flag", "decided", "002 FR-002.37a; a flag only", R, "COVERAGE_LOW_UNDER"),
    Entry(
        "live disagreement flag",
        "to_be_measured",
        "002 FTDD; a flag only",
        R,
        "LIVE_DISAGREE_ABOVE",
        experiment="replay-to-replay spread of bar-calls",
    ),
    Entry(
        "tier agreement, success under",
        "decided",
        "002 FR-002.39; a flag only",
        R,
        "TIER_SUCCESS_UNDER",
    ),
    Entry(
        "tier agreement, failure at", "decided", "002 FR-002.39; a flag only", R, "TIER_FAILURE_AT"
    ),
    Entry(
        "displayed interval z", "paper", f"{WILSON}, two-sided 95%; display only", R, "DISPLAY_Z"
    ),
    Entry(
        "wrong-tool loop streak",
        "to_be_measured",
        "002 FTID 3.7",
        "miassist_eval.score",
        "LOOP_STREAK",
        experiment="label 50 failed runs by hand; check agreement",
    ),
    Entry("goal text length", "decided", "002 FPRD", "miassist_eval.lint", "MAX_CHARS"),
    Entry(
        "goal text grade",
        "decided",
        "Flesch-Kincaid; cut-off decided in 002 FPRD",
        "miassist_eval.lint",
        "MAX_GRADE",
    ),
    Entry("success n", "operator", E15, bar_path="criteria.success.n"),
    Entry(
        "success z", "operator", f"{E15}; one-sided 95% ({WILSON})", bar_path="criteria.success.z"
    ),
    Entry("success lower bound", "operator", E15, bar_path="criteria.success.lower_bound"),
    Entry("first useful n", "operator", E15, bar_path="criteria.first_useful_active.n"),
    Entry("first useful z", "operator", E15, bar_path="criteria.first_useful_active.z"),
    Entry(
        "first useful lower bound",
        "operator",
        E15,
        bar_path="criteria.first_useful_active.lower_bound",
    ),
    Entry(
        "first useful seconds",
        "to_be_measured",
        "BRD, provisional",
        bar_path="criteria.first_useful_active.seconds",
        experiment="baseline distribution of active time to first useful result",
    ),
    Entry(
        "calls reduction",
        "to_be_measured",
        "BRD: at least a 50% cut, provisional",
        bar_path="criteria.calls_reduction.min",
        experiment="the baseline's run-to-run spread of bar-calls",
    ),
)

SCANNED: Final = ("miassist_eval.report", "miassist_eval.score", "miassist_eval.lint")

#: Each bar criterion's thresholds, for the report's sources line.
CRITERION_PREFIX: Final = {
    "success": "criteria.success.",
    "first_useful_active": "criteria.first_useful_active.",
    "calls_reduction": "criteria.calls_reduction.",
}


def criterion_sources(bar: Mapping[str, Any]) -> dict[str, list[str]]:
    """``{criterion: ["n = 30: operator decision, …", …]}`` from the register, values read live."""
    out: dict[str, list[str]] = {}
    for criterion, prefix in CRITERION_PREFIX.items():
        out[criterion] = [
            f"{e.bar_path.removeprefix(prefix)} = {e.value(bar)}: {e.label()}"
            for e in REGISTER
            if e.bar_path and e.bar_path.startswith(prefix)
        ]
    return out
