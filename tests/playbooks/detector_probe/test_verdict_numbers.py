"""The detector verdict's numbers (ENH-018 008 FPRD FR-008.8, .9, .10; FTASKS 6.1; FTID section 5).

Reproduces findings F6 (the AUROC low taken over sets the rung does not count, and unnamed), F7
(the operating point never stated) and F8 (a rate rounded across the bar it is judged against).
"""

from __future__ import annotations

from typing import Any

import pytest

from miassist.guidance.loader import Guidance
from miassist.playbooks._shared.calm import words
from miassist.playbooks.detector_probe import verdict

G = Guidance()


def say(key: str, **slots: Any) -> str:
    return words(G, "detector-probe", key, **slots)


def ev(view_id: str, name: str, low: float, *, ood: bool = False, counts: bool = True) -> dict:
    return {
        "dataset_id": view_id,
        "counts_towards_rung": counts,
        "metrics": {
            "name": name,
            "scored": True,
            "out_of_distribution": ood,
            "ci": {"low": low},
        },
    }


VIEWS = {
    "test": {"id": "v-test", "split": "test", "role": "test"},
    "ood": {"id": "v-ood", "split": "test", "role": "ood"},
}


def findings_report(*, caught: int = 300, positives: int = 410) -> dict[str, Any]:
    """The findings' F6/F7/F8 script, in miWorkbench's report shape."""
    return {
        "probe": {"rung": 2, "target_fpr": 0.01, "realised_fpr": 0.012},
        "catch_rate": {
            "sets": [{"name": "ood-a", "positives": positives, "caught": caught, "needed": 205}]
        },
        "threshold_transfer": {
            "shipped_threshold": 2.3,
            "per_set": [
                {"name": "refund · unseen", "recall_at_shipped": 0.73, "fpr_at_shipped": 0.02},
                {"name": "refund · test", "recall_at_shipped": 0.41, "fpr_at_shipped": 0.012},
            ],
        },
        "calibration_size": {"n_negatives": 640},
        "evaluations": [
            ev("v-ood", "refund · unseen", 0.71, ood=True),
            ev("v-test", "refund · test", 0.93),
            ev("v-blend", "blend-fit view", 0.52, counts=False),
        ],
    }


# -- FR-008.8 (F6) ------------------------------------------------------------------------------


@pytest.mark.finding("F6")
def test_auroc_low_is_over_counting_sets_and_every_set_is_named() -> None:
    f = verdict.facts(findings_report(), views=VIEWS)
    data = f.as_data()
    assert data["auroc_ci_low"] == 0.71, "the non-counting view's 0.52 must not be the low"
    assert data["auroc_ci_low_by_set"] == [
        {"name": "refund · unseen", "role": "ood", "counts_towards_rung": True, "low": 0.71},
        {"name": "refund · test", "role": "test", "counts_towards_rung": True, "low": 0.93},
        {"name": "blend-fit view", "role": None, "counts_towards_rung": False, "low": 0.52},
    ]
    text = verdict.render(f, say)
    assert "0.71" in text and "0.52" not in text
    assert "a set from a different source" in text and "weakest set" not in text


# -- FR-008.9 (F7) ------------------------------------------------------------------------------


@pytest.mark.finding("F7")
def test_operating_point_is_in_the_facts_and_the_words() -> None:
    f = verdict.facts(findings_report(), views=VIEWS)
    data = f.as_data()
    assert data["target_fpr"] == 0.01
    assert data["realised_fpr"] == 0.012
    assert data["in_distribution_recall"] == 0.41, "recall from the in-distribution set only"
    assert data["calibration_negatives"] == 640
    text = verdict.render(f, say)
    sentence = say(
        "verdict.operating_point", target="1", realised="1.2", recall="41", negatives=640
    )
    assert sentence in text
    expert = verdict.expert_line(f, say)
    assert "target 1%" in expert and "realised 1.2%" in expert and "recall 41%" in expert


# -- FR-008.10 (F8) -----------------------------------------------------------------------------


@pytest.mark.finding("F8")
@pytest.mark.parametrize(
    "k,n,higher,per,shown",
    [
        (204, 410, True, 100, "49.7"),
        (205, 410, True, 100, "50"),
        (1, 200, True, 100, "0.5"),
        (5, 200, True, 100, "2.5"),
        (199, 200, True, 100, "99.5"),
        (0, 200, True, 100, "0"),
        (3, 2000, False, 1000, "1.5"),
        (4, 1200, False, 1000, "3.4"),
        (1, 20000, False, 1000, "under 0.1"),
        (1, 3, False, 100, "33.4"),
        (1, 3, True, 100, "33.3"),
    ],
)
def test_fmt_rate_never_rounds_across_a_bar(k: int, n: int, higher: bool, per: int, shown: str):
    assert verdict.fmt_rate(k, n, higher_is_better=higher, per=per) == shown


@pytest.mark.finding("F8")
def test_a_catch_rate_below_the_bar_never_reads_as_the_bar() -> None:
    f = verdict.facts(findings_report(caught=204), views=VIEWS)
    assert f.ood_sets[0]["rate"] == pytest.approx(204 / 410 * 100), "facts keep the exact ratio"
    text = verdict.render(f, say)
    assert "204 of 410" in text and "49.7%" in text and "50%" not in text
    assert text.index("204 of 410") < text.index("49.7%"), "the count comes first"
    assert "204/410 (49.7%)" in verdict.expert_line(f, say)


@pytest.mark.finding("F8")
def test_false_alarms_round_up() -> None:
    report = findings_report()
    report["everyday_text"] = {
        "sets": [{"name": "e", "rows": 2000, "false_alarms": 3, "allowed": 40, "counts": True}]
    }
    report["nonsense_text"] = {
        "sets": [{"name": "n", "rows": 20000, "false_alarms": 1, "allowed": 400, "counts": True}]
    }
    text = verdict.render(verdict.facts(report, views=VIEWS), say)
    assert "1.5 false alarms per 1,000" in text
    assert "under 0.1 false alarms per 1,000" in text


def _everyday(alarms: int, allowed: int, rows: int) -> dict[str, Any]:
    block = {
        "sets": [
            {"name": "e", "counts": True, "rows": rows, "false_alarms": alarms, "allowed": allowed}
        ]
    }
    return verdict.facts({"everyday_text": block}).everyday_sets[0]


@pytest.mark.finding("F8")
@pytest.mark.parametrize(
    "alarms,allowed,rows",
    [(32, 31, 20_000), (2, 1, 100_000), (3, 2, 2_000), (31, 31, 20_000)],
)
def test_a_failing_alarm_rate_never_reads_as_within_its_allowance(
    alarms: int, allowed: int, rows: int
) -> None:
    """Review of 008 (S22): the allowance rounds DOWN, the rate UP, and when both would show
    the same text the counts are shown, so a failing rate never looks within its allowance."""
    s = _everyday(alarms, allowed, rows)
    if alarms > allowed:
        assert s["per_1000_text"] != s["allowed_per_1000_text"], s
    else:
        assert " in " not in s["per_1000_text"], "counts are shown only for a failing rate"


@pytest.mark.finding("F8")
def test_32_against_31_in_20000_shows_the_allowance_rounded_down() -> None:
    s = _everyday(32, 31, 20_000)
    assert (s["per_1000_text"], s["allowed_per_1000_text"]) == ("1.6", "1.5")
