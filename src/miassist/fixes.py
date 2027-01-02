"""ENH-018 fix ids (008 FTID IC-5; FTDD section 2): constants, and the ``fixes`` list each answer
carries so a reader can tell which corrections it was computed under."""

from __future__ import annotations

from typing import Final

FIX: Final = "ENH-018/008/{}"

#: ``miassist_steering_try``: the fluency rule v2 (F1), the baseline (F2), order (F3), direction
#: read later (N1), the seed (N3) and the cleaned ladder (F9).
STEERING_TRY: Final = tuple(FIX.format(i) for i in ("F1", "F2", "F3", "N1", "N3", "F9"))

#: ``miassist_steering_save``: the combined check judges the baseline first (F2) under rule v2
#: (F1), and the saved strengths came from an order-free (F3), cleaned (F9) ladder.
STEERING_SAVE: Final = tuple(FIX.format(i) for i in ("F1", "F2", "F3", "F9"))

#: ``miassist_detector_verdict``: counting sets only (F6), the operating point (F7), rates never
#: rounded across a bar (F8) and the caveat keyed by split (N2). F4 is a fact with no fix and F5 was
#: withdrawn (FPRD FR-008.11), so neither is a fix id.
DETECTOR_VERDICT: Final = tuple(FIX.format(i) for i in ("F6", "F7", "F8", "N2"))

#: What a stored row computed before the fixes needs re-doing for (FTDD section 2).
PROFILE_BEFORE: Final = tuple(FIX.format(i) for i in ("F1", "F3", "F9"))
CAVEAT_BEFORE: Final = (FIX.format("N2"),)

#: The evaluation report (bar v2, Wilson rule unrounded: F10).
REPORT: Final = (FIX.format("F10"),)

#: The rule ids written beside a stored row, so a later read can tell it was computed after.
CAVEAT_RULE: Final = "splits/2"
