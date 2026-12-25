"""FR-008.17 (F12, N5): one test per row of the findings' mutation table, recast to the v2 bar's
n = 30 where the bar matters. Each row names the mutation that must turn it red."""

from __future__ import annotations

import pytest

from miassist_eval import bar as barmod
from miassist_eval import cli, report
from tests.support.records import rec, runs

BAR = barmod.load(cli.BAR_PATH)
N = BAR["criteria"]["success"]["n"]
pytestmark = pytest.mark.finding("N5")


@pytest.mark.finding("F12")
def test_22_exactly_the_smallest_passing_count_is_pass() -> None:
    assert report.verdicts(runs(N, failures=3), BAR, 40)["success"] == "PASS"  # 27/30
    assert report.verdicts(runs(N, failures=4), BAR, 40)["success"] == "FAIL"  # 26/30


@pytest.mark.finding("F12")
def test_23_median_exactly_half_the_baseline_is_pass() -> None:
    assert report.verdicts(runs(N, bar_calls=20), BAR, 40)["calls"] == "PASS"
    assert report.verdicts(runs(N, bar_calls=21), BAR, 40)["calls"] == "FAIL"


@pytest.mark.finding("F12")
def test_24_exactly_600_seconds_is_not_fast() -> None:
    recs = runs(26) + runs(4, 26, first_useful=600.0)  # 26 fast if 600 is not fast, 30 if it is
    assert report.verdicts(recs, BAR, 40)["time"] == "FAIL"


@pytest.mark.finding("F12")
def test_e1_exactly_the_smallest_fast_count_is_pass() -> None:
    recs = runs(27) + runs(3, 27, first_useful=600.0)  # 27 fast of 30
    assert report.verdicts(recs, BAR, 40)["time"] == "PASS"


@pytest.mark.finding("F12")
def test_25_two_baseline_successes_use_the_reference_path_three_use_the_runs() -> None:
    two = runs(N, 1000, failures=N - 2, surface="baseline", bar_calls=24)
    three = runs(N, 1000, failures=N - 3, surface="baseline", bar_calls=24)
    assert report.baseline_median(two, 60, N)[:2] == (60.0, "reference_path")
    assert report.baseline_median(three, 60, N) == (24, "baseline_runs", 3)


@pytest.mark.finding("F11")
def test_e2_a_failures_calls_are_outside_the_judged_median() -> None:
    # 28 successes (13 at 18, 15 at 22) and 2 cheap failures at 5 calls: successes' median 22,
    # all-run median 20. The limit is 0.5 x 40 = 20: judged on successes it FAILS.
    recs = runs(2, failures=2, bar_calls=5) + runs(13, 2, bar_calls=18) + runs(15, 15, bar_calls=22)
    assert report.verdicts(recs, BAR, 40)["calls"] == "FAIL"


@pytest.mark.finding("F10")
def test_e3_wilson_nine_of_ten_is_known() -> None:
    assert report.wilson(9, 10, 1.96) == (0.5958, 0.9821)
    assert report.wilson_lower(9, 10, 1.96) == pytest.approx(0.5958436145, abs=1e-9)


def test_e6_the_live_flag_fires_above_25_percent_not_at_it() -> None:
    at = [rec(500, surface="baseline", bar_calls=50)]
    above = [rec(501, surface="baseline", bar_calls=51)]
    assert report.live_row(at, 40)["flag"] is None
    assert report.live_row(above, 40)["flag"]


def test_e7_tier_agreement_at_exactly_09_n_fires() -> None:
    cell = runs(N, failures=N - 27, surface="baseline")  # 27/30 = 0.9 x n
    assert report.tier_agreement(rec(1, "failed", "x", surface="baseline"), cell, N)
    cell = runs(N, failures=N - 26, surface="baseline")
    assert report.tier_agreement(rec(1, "failed", "x", surface="baseline"), cell, N) is None


@pytest.mark.finding("F10")
def test_the_displayed_lower_bound_never_reaches_a_bar_it_fails() -> None:
    """Review of 008 (NIT): 87 of 99 at z 1.96 has an exact lower bound of 0.79999…; rounded
    it would read 0.8 while failing a 0.80 bar. The display floors the lower end."""
    exact = report.wilson_lower(87, 99, 1.96)
    assert exact < 0.8
    shown = report.wilson(87, 99, 1.96)
    assert shown is not None and shown[0] < 0.8 and shown[0] <= exact
    assert report.wilson(0, 10)[0] == 0.0
