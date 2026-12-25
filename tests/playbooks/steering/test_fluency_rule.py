"""The fluency rule at its boundary (005 FPRD FR-005.13; 008 FR-008.1, FTASKS 3.3).

ENH-012 acceptance, round 1 (review/enh012-acceptance, 2026-11-26): control E5-S01 moved the collapse
threshold and the whole suite stayed green, because the fixtures sat far from the line. These cases
sit on the line of rule ``miassist.fluency/2`` (``LOOP_AT``; the TTR cases of rule 1 are retired
with it, 008 FTASKS 3.3).
"""

from __future__ import annotations

import pytest

from miassist.guidance.loader import Guidance
from miassist.playbooks.steering import fluency

AT_THE_LINE = "rain cloud wind rain cloud wind rain cloud"  # 6 trigrams, 3 distinct: 0.5
BELOW_THE_LINE = "rain cloud wind rain cloud wind rain"  # 5 trigrams, 3 distinct: 0.4
THREE_WORDS = "rain cloud wind"  # under LOOP_N + 1 units: no trigram can repeat


@pytest.mark.finding("F1")
@pytest.mark.parametrize(
    "text,share,fluent",
    [(AT_THE_LINE, 0.5, False), (BELOW_THE_LINE, 0.4, True), (THREE_WORDS, 0.0, True)],
    ids=["at-the-line", "below-the-line", "three-words"],
)
def test_the_rule_at_its_boundary(text: str, share: float, fluent: bool) -> None:
    j = fluency.judge(text)
    assert round(j.loop_share, 6) == share and j.fluent is fluent


@pytest.mark.finding("F1")
@pytest.mark.parametrize(
    "scripts,fluent",
    [("Hello friend мир", True), ("Hello friend мир שלום", False)],
    ids=["two-scripts", "three-scripts"],
)
def test_the_script_count_at_its_boundary(scripts: str, fluent: bool) -> None:
    """``SCRIPTS_MAX`` with the context holding them all, so only the count decides."""
    j = fluency.judge(scripts, "Hello мир שלום")
    assert j.fluent is fluent


def test_a_reply_below_the_line_ends_the_usable_range() -> None:
    verdict = fluency.verdict(BELOW_THE_LINE, [(1.0, BELOW_THE_LINE), (2.0, AT_THE_LINE)])
    assert (verdict.usable, verdict.first_collapse) == (1.0, 2.0)


def test_the_stated_rule_is_the_rule_applied() -> None:
    """The verdict quotes the rule in words; the numbers it applies are those words."""
    assert fluency.RULE == "miassist.fluency/2" and fluency.LOOP_N == 3
    assert (fluency.LOOP_AT, fluency.SCRIPTS_MAX, fluency.NEW_SCRIPTS_MAX) == (0.5, 3, 2)
    text = Guidance().playbooks["steering"].texts["verdict.rule"]
    assert fluency.RULE in text and "half or more of its three-word runs" in text
    assert "three or more scripts, or two or more" in text and "provisional" in text
