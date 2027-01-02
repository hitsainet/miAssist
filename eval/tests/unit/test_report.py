"""FR-002.30-FR-002.34, FR-002.37a, FR-002.39, FR-002.44-FR-002.46."""

from __future__ import annotations

import copy

import pytest

from miassist_eval import bar as barmod
from miassist_eval import cli, report
from tests.support.records import PLAYBOOK_OF, SHA, rec, runs

BAR = barmod.load(cli.BAR_PATH)
N = BAR["criteria"]["success"]["n"]


def confirmed_bar() -> dict:
    bar = copy.deepcopy(BAR)
    for name in barmod.CRITERIA:
        bar = barmod.approve(bar, name, by="operator", words="ok", on="2026-12-16")
    bar.update(
        status="confirmed",
        confirmed_on="2026-11-20",
        words="ok",
        baseline_report="b",
        baseline_goal_set_sha256=SHA,
    )
    return bar


def all_cells(n: int = N, **kw) -> list[dict]:
    out = []
    for goal in PLAYBOOK_OF:
        for client in ("claude_code", "open_webui"):
            out += [rec(i + 100 * len(out), goal=goal, client=client, **kw) for i in range(n)]
    return out


def baseline(n: int = N, bar_calls: int = 40) -> list[dict]:
    out = []
    for goal in PLAYBOOK_OF:
        for client in ("claude_code", "open_webui"):
            out += [
                rec(
                    1000 + i + 100 * len(out),
                    goal=goal,
                    client=client,
                    surface="baseline",
                    bar_calls=bar_calls,
                )
                for i in range(n)
            ]
    return out


def summarise(records, **kw):
    return report.summarise(
        "t",
        records,
        kw.pop("rejected", []),
        kw.pop("bar", confirmed_bar()),
        kw.pop("approved", True),
        PLAYBOOK_OF,
        ["s"],
        **kw,
    )


def cell(summary, playbook, client="claude_code", surface="miassist", tier="1b"):
    return next(c for c in summary["cells"] if c["key"] == [playbook, client, surface, tier])


def test_n_minus_one_valid_runs_read_not_measured_even_if_all_succeeded() -> None:
    s = summarise(runs(N - 1))
    assert cell(s, "detector-probe")["verdicts"]["success"] == "NOT MEASURED"


def test_no_attempt_is_not_run() -> None:
    s = summarise(runs(N))
    assert cell(s, "dataset")["verdicts"] == {
        "success": "NOT RUN",
        "calls": "NOT RUN",
        "time": "NOT RUN",
    }


def test_first_n_in_attempt_order() -> None:
    recs = runs(4) + runs(N, 4)
    for r in recs[:4]:
        r["outcome"], r["cls"] = "failed", "time_limit"
    assert sum(r["outcome"] == "success" for r in report.first_n(recs, N)) == N - 4
    assert report.verdicts(recs, confirmed_bar(), 40)["success"] == "FAIL"


def test_invalid_runs_are_skipped_not_counted() -> None:
    recs = [rec(0, "invalid", "provider_error")] + runs(N, 1)
    assert report.verdicts(recs, confirmed_bar(), 40)["success"] == "PASS"


def test_bar_met_only_when_every_required_cell_passes() -> None:
    s = summarise(all_cells(), baseline=baseline())
    assert s["verdict"] == "BAR MET", s["reasons"]


def test_removing_one_required_cell_reads_bar_not_met_naming_it_not_run() -> None:
    runs = [
        r
        for r in all_cells()
        if not (r["goal"]["id"] == "tone-warmer" and r["client"]["name"] == "open_webui")
    ]
    s = summarise(runs, baseline=baseline())
    assert s["verdict"] == "BAR NOT MET"
    assert "steering/open_webui/miassist/1b" in s["reasons"][0] and "NOT RUN" in s["reasons"][0]


def test_the_provisional_bar_heading() -> None:
    s = summarise(all_cells(), bar=BAR, baseline=baseline())
    assert "PROVISIONAL BAR" in s["headings"]


def test_goals_not_approved_heading_and_no_verdict() -> None:
    s = summarise(all_cells(), approved=False, baseline=baseline())
    assert "GOALS NOT APPROVED" in s["headings"] and s["verdict"] == "NO VERDICT"
    assert all(set(c["verdicts"].values()) == {"NO VERDICT"} for c in s["cells"])


def test_comparability_refused_by_model_id() -> None:
    s = summarise(all_cells(model="m-2"), baseline=baseline())
    why = {c["why"] for c in s["comparisons"]}
    assert why == {"not_comparable: model id"}
    assert cell(s, "detector-probe")["verdicts"]["calls"] == "NOT MEASURED"


def test_comparability_refused_by_goal_set_hash() -> None:
    s = summarise(all_cells(goal_sha="b" * 64), baseline=baseline())
    assert {c["why"] for c in s["comparisons"]} == {"not_comparable: goal set"}


def test_reference_path_fallback_is_flagged() -> None:
    base = baseline(bar_calls=40)
    for r in base:
        r["outcome"] = "failed"
    s = summarise(all_cells(), baseline=base, reference_calls={"detector-probe": 30})
    c = cell(s, "detector-probe")
    assert c["baseline_basis"] == "reference_path"
    assert c["verdicts"]["calls"] == "PASS"  # 10 <= 0.5 * 30


def test_manual_not_run_counted_and_blocking() -> None:
    manual = {
        "desktop": {"items": [{"id": "m1", "result": "pass"}, {"id": "m2", "result": "not_run"}]}
    }
    s = summarise(all_cells(), baseline=baseline(), manual=manual)
    assert s["manual"]["desktop"]["not_run"] == 1 and s["verdict"] == "BAR NOT MET"


def test_a_manual_fail_blocks_without_a_waiver_and_not_with_one() -> None:
    fail = {"desktop": {"items": [{"id": "m1", "result": "fail"}]}}
    assert summarise(all_cells(), baseline=baseline(), manual=fail)["verdict"] == "BAR NOT MET"
    waived = {
        "desktop": {
            "items": [
                {
                    "id": "m1",
                    "result": "fail",
                    "waiver": {"by": "operator", "on": "d", "words": "known"},
                }
            ]
        }
    }
    assert summarise(all_cells(), baseline=baseline(), manual=waived)["verdict"] == "BAR MET"


def test_a_failed_tier2_run_blocks() -> None:
    assert summarise(all_cells(), baseline=baseline(), tier2_ok=False)["verdict"] == "BAR NOT MET"


# ---------------------------------------------------------------- the baseline (FR-002.37a)
def base_cell(off: int, n: int = 10) -> list[dict]:
    return [
        rec(
            i,
            "failed" if i < off else "success",
            "off_recording" if i < off else None,
            surface="baseline",
        )
        for i in range(n)
    ]


def test_baseline_coverage_and_both_success_figures() -> None:
    c = report.coverage(base_cell(3))
    assert c == {
        "coverage": 0.7,
        "success_off_recording_as_failure": "7/10",
        "success_on_recording_only": "7/7",
        "off_recording": 3,
        "flag": None,
    }


def test_low_coverage_under_70_percent() -> None:
    assert report.coverage(base_cell(4))["flag"] == "LOW COVERAGE"


def test_baseline_cells_carry_coverage_and_the_live_row() -> None:
    live = [rec(500, surface="baseline", bar_calls=60), rec(501, surface="baseline", bar_calls=60)]
    s = summarise(base_cell(3), live=live)
    c = cell(s, "detector-probe", surface="baseline")
    assert c["coverage"]["off_recording"] == 3
    assert c["live"]["median_bar_calls"] == 60
    assert c["live"]["flag"] and "25%" in c["live"]["flag"]


def test_tier_agreement_flags_both_disagreements() -> None:
    low = base_cell(16, N)  # 14/30
    high = base_cell(0, N)  # 30/30
    assert report.tier_agreement(rec(1, "success", surface="baseline"), low, N)
    assert report.tier_agreement(rec(1, "failed", "x", surface="baseline"), high, N)
    assert report.tier_agreement(rec(1, "success", surface="baseline"), high, N) is None


def test_render_reads_the_summary_only(tmp_path) -> None:
    s = summarise(all_cells(), baseline=baseline())
    report.write(tmp_path, s)
    text = (tmp_path / "REPORT.md").read_text()
    assert "BAR MET" in text and "## Method" in text and ("EST" in text or "EDT" in text)


@pytest.mark.parametrize("k,n", [(9, 10), (10, 10), (0, 10)])
def test_wilson_is_informational(k: int, n: int) -> None:
    lo, hi = report.wilson(k, n)
    assert 0 <= lo <= k / n <= hi <= 1


def test_a_baseline_cell_with_live_recordings_but_no_live_row_fails_validation() -> None:
    from miassist_eval import schemas

    live = [rec(500, surface="baseline", bar_calls=10)]
    s = summarise(base_cell(0), live=live)
    assert schemas.errors("eval-report", s) == []
    cell(s, "detector-probe", surface="baseline").pop("live")
    assert schemas.errors("eval-report", s)


def test_a_baseline_cell_without_coverage_fails_validation() -> None:
    from miassist_eval import schemas

    s = summarise(base_cell(3))
    cell(s, "detector-probe", surface="baseline").pop("coverage")
    assert schemas.errors("eval-report", s)


# ---------------------------------------------------------------- first_n (FR-008.15)
@pytest.mark.finding("F10")
def test_first_n_takes_the_bars_n_in_attempt_order() -> None:
    recs = list(reversed(runs(N + 10)))
    got = report.first_n(recs, N)
    assert [r["attempt_order"] for r in got] == list(range(N))


@pytest.mark.finding("F10")
def test_a_cell_is_judged_on_the_first_n_not_the_first_ten() -> None:
    # 10 successes then 20 failures: under the old first10 this read 10/10.
    recs = runs(10) + runs(N - 10, 10, failures=N - 10)
    assert report.verdicts(recs, confirmed_bar(), 40)["success"] == "FAIL"


@pytest.mark.finding("F10")
def test_the_tier_agreement_shares_are_of_n() -> None:
    assert report.tier_agreement(rec(1, "success", surface="baseline"), base_cell(15, N), N) is None
    assert report.tier_agreement(rec(1, "success", surface="baseline"), base_cell(16, N), N)


# ---------------------------------------------------------------- the calls median (FR-008.16)
@pytest.mark.finding("F11")
def test_the_cell_declares_both_medians_and_what_was_counted() -> None:
    recs = runs(2, failures=2, bar_calls=5) + runs(N - 2, 2, bar_calls=18)
    s = summarise(recs, baseline=baseline())
    c = cell(s, "detector-probe")
    assert c["calls_median_judged"] == 18 and c["calls_median_all"] == 18.0
    assert c["successes_counted"] == N - 2 and c["baseline_survivors"] == N


@pytest.mark.finding("F11")
def test_few_baseline_survivors_are_flagged() -> None:
    base = baseline()
    for r in base:
        if r["attempt_order"] % 100 >= 4:  # 4 survivors per cell
            r["outcome"], r["cls"] = "failed", "turn_limit"
    s = summarise(all_cells(), baseline=base, reference_calls={"detector-probe": 30})
    c = cell(s, "detector-probe")
    assert c["baseline_basis"] == "baseline_runs" and c["baseline_survivors"] == 4
    assert "few_baseline_survivors" in c["flags"]
    s = summarise(all_cells(), baseline=baseline())
    assert "few_baseline_survivors" not in cell(s, "detector-probe")["flags"]


@pytest.mark.finding("F11")
def test_the_method_text_states_the_rule_and_the_calls_definition(tmp_path) -> None:
    s = summarise(all_cells(), baseline=baseline())
    report.write(tmp_path, s)
    text = (tmp_path / "REPORT.md").read_text()
    assert "informational" not in text
    assert "Wilson lower bound" in text and "n = 30" in text and "z = 1.645" in text
    assert "0.75" in text and "successful runs only" in text


@pytest.mark.finding("F10")
def test_the_summary_names_its_bar_and_each_criterions_status() -> None:
    s = summarise(all_cells(), bar={**BAR, "approvals": []}, baseline=baseline())
    assert s["bar_schema"] == "miassist.eval-bar/v2"
    assert s["fixes"] == ["ENH-018/008/F10"]
    assert s["criteria_sources"]["success"][0].startswith("n = 30: operator decision")
    assert s["criteria_status"] == {name: "provisional" for name in barmod.CRITERIA}
    s = summarise(all_cells(), bar=BAR, baseline=baseline())
    assert s["criteria_status"]["success"] == "approved by Sean McIntyre on 2026-12-16"
    assert s["criteria_status"]["calls_reduction"] == "provisional"
    s = summarise(all_cells(), baseline=baseline())
    assert s["criteria_status"]["success"] == "approved by operator on 2026-12-16"
    assert "PROVISIONAL BAR" not in s["headings"]


@pytest.mark.finding("F10")
def test_publish_refuses_a_summary_judged_under_bar_v1() -> None:
    from miassist_eval import classes

    s = summarise(all_cells(), baseline=baseline())
    assert report.publish(s)["bar_schema"] == "miassist.eval-bar/v2"
    s.pop("bar_schema")
    with pytest.raises(classes.Refusal) as info:
        report.publish(s)
    assert info.value.cls == "report_bar_v1"
