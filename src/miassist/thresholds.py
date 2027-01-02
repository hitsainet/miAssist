"""Where every threshold comes from (008 FR-008.21; FTID IC-4 and section 8).

Each entry names the module and attribute that hold a constant, never a copy of its value: the
value is read from the module when it is shown or tested. ``kind`` says what the source is:

- ``paper``: a published result, named in ``source``;
- ``operator``: the operator's decision, dated;
- ``decided``: a design document's choice, not measured, named in ``source``;
- ``to_be_measured``: provisional, with the ``experiment`` that would set it;
- ``not_a_gate``: a number that judges nothing (a size, a timeout, a seed).

``tests/contract/test_threshold_register.py`` scans ``SCANNED`` for module-level numeric constants
and fails on any not registered here.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any, Final, Literal

Kind = Literal["paper", "operator", "decided", "to_be_measured", "not_a_gate"]

STEERING: Final = "miassist.playbooks.steering"
FLUENCY_V2: Final = "miassist-fluency-v2 (about 200 labelled steered replies, by language)"
ONSET: Final = "steering-collapse-onset (bisection per feature and model, findings F9 table)"


@dataclass(frozen=True)
class Entry:
    name: str
    module: str
    attribute: str
    kind: Kind
    source: str
    experiment: str | None = None
    #: A key inside a mapping constant (``GENERATION["max_new_tokens"]``).
    key: str | None = None

    def value(self) -> Any:
        held = getattr(importlib.import_module(self.module), self.attribute)
        return held[self.key] if self.key is not None else held

    def label(self) -> str:
        """The words shown beside the threshold wherever it is shown."""
        if self.kind == "to_be_measured":
            return f"provisional, to be measured ({self.experiment})"
        return {
            "paper": f"from {self.source}",
            "operator": f"operator decision, {self.source}",
            "decided": f"decided, not measured ({self.source})",
            "not_a_gate": "not a gate",
        }[self.kind]


REGISTER: Final[tuple[Entry, ...]] = (
    Entry(
        "loop n-gram", f"{STEERING}.fluency", "LOOP_N", "to_be_measured", "008 FTID 2", FLUENCY_V2
    ),
    Entry(
        "loop share", f"{STEERING}.fluency", "LOOP_AT", "to_be_measured", "008 FPRD 10", FLUENCY_V2
    ),
    Entry(
        "scripts in a reply",
        f"{STEERING}.fluency",
        "SCRIPTS_MAX",
        "to_be_measured",
        "008 FPRD 10",
        FLUENCY_V2,
    ),
    Entry(
        "new scripts in a reply",
        f"{STEERING}.fluency",
        "NEW_SCRIPTS_MAX",
        "to_be_measured",
        "008 FPRD 10",
        FLUENCY_V2,
    ),
    Entry(
        "script share",
        f"{STEERING}.fluency",
        "SCRIPT_MIN_SHARE",
        "to_be_measured",
        "008 FPRD 10",
        FLUENCY_V2,
    ),
    Entry("excerpt length", f"{STEERING}.fluency", "EXCERPT", "not_a_gate", "display only"),
    Entry(
        "relative ladder",
        f"{STEERING}.strengths",
        "R",
        "to_be_measured",
        "008 FTID 3: fractions of the residual norm (miWorkbench 057 FR-057.44)",
        ONSET,
    ),
    Entry(
        "gentle relative ladder",
        f"{STEERING}.strengths",
        "GENTLE_R",
        "to_be_measured",
        "008 FTID 3",
        ONSET,
    ),
    Entry(
        "fallback ladder",
        f"{STEERING}.strengths",
        "FRACTIONS",
        "to_be_measured",
        "005 FTDD; guide, one model",
        ONSET,
    ),
    Entry(
        "gentle fallback ladder",
        f"{STEERING}.strengths",
        "GENTLE",
        "to_be_measured",
        "005 FTDD",
        ONSET,
    ),
    Entry("strength cap", f"{STEERING}.strengths", "CAP", "to_be_measured", "BRD E3", ONSET),
    Entry(
        "rungs in a ladder",
        f"{STEERING}.strengths",
        "MIN_RUNGS",
        "decided",
        "008 FTID 3: a sweep compares at least two strengths",
    ),
    Entry(
        "poll window",
        f"{STEERING}.actions",
        "POLL_WINDOW_S",
        "not_a_gate",
        "wall time only (findings N1)",
    ),
    Entry(
        "poll interval", f"{STEERING}.actions", "POLL_INTERVAL_S", "not_a_gate", "wall time only"
    ),
    Entry(
        "sweep seed",
        f"{STEERING}.actions",
        "SWEEP_SEED",
        "not_a_gate",
        "008 FPRD 10; flip rate to be measured (steering-seed-flip-rate)",
    ),
    Entry(
        "reply length",
        f"{STEERING}.actions",
        "GENERATION",
        "decided",
        "005 FTDD; the fluency rule is set at this length",
        key="max_new_tokens",
    ),
    Entry(
        "sampling temperature",
        f"{STEERING}.actions",
        "GENERATION",
        "decided",
        "005 FTDD",
        key="temperature",
    ),
    Entry(
        "sampling top-p", f"{STEERING}.actions", "GENERATION", "decided", "005 FTDD", key="top_p"
    ),
    Entry(
        "cluster dial",
        f"{STEERING}.actions",
        "BUDGET",
        "decided",
        "005 FPRD: a dial that cannot pass the usable strength",
    ),
    Entry("trial length", f"{STEERING}.actions", "TRIAL_TOKENS", "decided", "005 FTDD"),
    Entry(
        "unsampled rows",
        "miassist.playbooks.detector_probe.defaults",
        "MAX_UNSAMPLED_ROWS",
        "not_a_gate",
        "a size: larger sets are sampled",
    ),
    Entry(
        "target false-alarm rate",
        "miassist.playbooks.detector_probe.defaults",
        "DEFAULT_TARGET_FPR",
        "decided",
        "003 FPRD, 1 in 100, mirrors miWorkbench's default; stated in the verdict (F7)",
    ),
    Entry(
        "dataset name length",
        "miassist.playbooks.dataset.recipe",
        "NAME_MAX",
        "not_a_gate",
        "miDataworks DATASET_NAME_PATTERN",
    ),
    Entry(
        "default split",
        "miassist.playbooks.dataset.recipe",
        "SPLIT_FRACTIONS",
        "to_be_measured",
        "004 FPRD Q3",
        "smallest test split giving the detector playbook's AUROC interval, per dataset size",
    ),
)

#: The modules whose module-level numeric constants must each be registered.
SCANNED: Final = (
    f"{STEERING}.fluency",
    f"{STEERING}.strengths",
    f"{STEERING}.actions",
    "miassist.playbooks.detector_probe.defaults",
    "miassist.playbooks.dataset.recipe",
)


def entry(module: str, attribute: str, key: str | None = None) -> Entry:
    for e in REGISTER:
        if (e.module, e.attribute, e.key) == (module, attribute, key):
            return e
    raise KeyError(f"{module}.{attribute} is not registered")
