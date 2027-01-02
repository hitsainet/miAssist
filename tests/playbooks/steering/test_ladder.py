"""Sweep ladders (008 FR-008.6 fallback half, Q5; FTID section 3; traps T5, T6, T12).

The relative ladder (``scale_of``, FR-008.6's first half) reads miWorkbench 057's ``steering_scale``
(FR-057.44; FTASKS 5.4-5.6).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from miassist.playbooks.steering import strengths
from tests.playbooks.steering.fake import COLLAPSED, FLUENT, Steering
from tests.playbooks.steering.support import Session, data

FILE = "/api/v1/mcp/approvals"
STEERING = Path(__file__).resolve().parents[3] / "src" / "miassist" / "playbooks" / "steering"


@pytest.mark.finding("F9")
def test_sig3() -> None:
    assert [strengths.sig3(x) for x in (0.002, 1.23456, 123.456, -0.0156)] == [
        0.002,
        1.23,
        123.0,
        -0.0156,
    ]


@pytest.mark.finding("F9")
@pytest.mark.parametrize(
    "max_act,want",
    [
        (0.04, [0.002, 0.004, 0.006, 0.01, 0.016]),
        (10.0, [0.5, 1.0, 1.5, 2.5, 4.0]),
        (2000.0, [100.0, 200.0, 300.0]),
        (5000.0, [250.0, 300.0]),
    ],
)
def test_the_fallback_ladder_has_no_zero_and_no_repeat(max_act: float, want: list[float]) -> None:
    values, unit = strengths.ladder({"max_activation": max_act}, "more")
    assert values == want and unit == "max_activation_fraction"
    less, _ = strengths.ladder({"max_activation": max_act}, "less")
    assert less == [-v for v in want]


@pytest.mark.finding("F9")
def test_the_gentle_ladder_goes_through_the_same_cleaning() -> None:
    """T12: the gentle ladder at 0.04 kept zeros before (``[0.0, 0.0, 0.0, 0.0]``)."""
    values, unit = strengths.ladder({"max_activation": 0.04}, "less", gentle=True)
    assert values == [-0.0004, -0.0008, -0.0012, -0.002] and unit == "max_activation_fraction"


def test_no_real_max_activation_is_still_refused() -> None:
    for bad in (None, 0, -1.0, True):
        with pytest.raises(strengths.NoRealMaxActivation):
            strengths.ladder({"max_activation": bad}, "more")


@pytest.mark.finding("F3")
@pytest.mark.finding("F9")
@pytest.mark.parametrize(
    "values,code",
    [
        ([-4.0, 1.0, 2.0], "strengths_mixed_sign"),
        ([1.0, 1.001, 0.0], "no_usable_ladder"),
        ([0.0, 0.0], "no_usable_ladder"),
    ],
)
def test_bad_caller_ladders_are_refused(values: list[float], code: str) -> None:
    with pytest.raises(strengths.LadderRefused) as err:
        strengths.clean_ladder(values)
    assert err.value.code == code


@pytest.mark.finding("F9")
def test_clean_ladder_sorts_caps_and_drops() -> None:
    """T6: two-decimal rounding made 0.001 a zero and 0.0041 a repeat of 0.004; sig3 keeps both."""
    assert strengths.clean_ladder([4.0, 0.0, 1.0, 1.0, 0.001, 900.0]) == [0.001, 1.0, 4.0, 300.0]
    assert strengths.clean_ladder([-0.004, -0.0041]) == [-0.004, -0.0041]


@pytest.mark.finding("F3")
async def test_a_mixed_sign_ladder_is_refused_before_anything_is_filed() -> None:
    async with Session(Steering()) as s:
        result = await s.call(
            "miassist_steering_try",
            {"feature": "evalfx-feat-1", "prompt": "Hi.", "strengths": [-4.0, 1.0, 2.0]},
        )
        filed = s.log("miworkbench", "POST", FILE)
    assert result.is_error and result.content[0].text.startswith("strengths_mixed_sign:")
    assert filed == []


@pytest.mark.finding("F9")
async def test_a_caller_ladder_is_cleaned_and_filed_sorted() -> None:
    async with Session(Steering()) as s:
        result = await s.call(
            "miassist_steering_try",
            {"feature": "evalfx-feat-1", "prompt": "Hi.", "strengths": [-2.0, -0.5, -0.5, -1.0]},
        )
        (filed,) = s.log("miworkbench", "POST", FILE)
    assert filed.body["payload"]["strength_values"] == [-0.5, -1.0, -2.0]
    assert data(result)["strength_unit"] == "caller"


@pytest.mark.finding("F9")
async def test_the_default_ladder_is_labelled() -> None:
    async with Session(Steering(sweep_texts=[FLUENT, COLLAPSED])) as s:
        result = await s.call(
            "miassist_steering_try", {"feature": "evalfx-feat-1", "prompt": "Hi."}
        )
    assert data(result)["strength_unit"] == "max_activation_fraction"


@pytest.mark.finding("N4")
def test_fluency_never_reads_perplexity() -> None:
    """FR-008.7: miWorkbench's sweep perplexity is read under the steered model (N4)."""
    hits = [p.name for p in STEERING.rglob("*.py") if "perplexity" in p.read_text("utf-8")]
    assert hits == []


# -- the relative ladder (FR-008.6 first half; FTASKS 5.5) --------------------------------------------

SCALE_60 = {"decoder_norm": 0.5, "residual_norm_reference": 30.0}


@pytest.mark.finding("F9")
def test_the_relative_ladder_is_fractions_of_the_residual_norm() -> None:
    facts = {"max_activation": 10.0, "steering_scale": SCALE_60}
    assert strengths.scale_of(facts) == 60.0
    assert strengths.ladder(facts, "more") == ([1.5, 3.0, 6.0, 12.0, 24.0], "relative_push")
    less, unit = strengths.ladder(facts, "less", gentle=True)
    assert less == [-0.3, -0.6, -0.9, -1.5] and unit == "relative_push"


@pytest.mark.finding("F9")
@pytest.mark.parametrize(
    "block",
    [
        None,
        {"decoder_norm": 0.5, "residual_norm_reference": None},  # a pre-057 extraction
        {"decoder_norm": 0.0, "residual_norm_reference": 30.0},
        {"decoder_norm": 0.5, "residual_norm_reference": float("inf")},
        {"decoder_norm": float("nan"), "residual_norm_reference": 30.0},
        {"decoder_norm": 0.5, "residual_norm_reference": -3.0},
        {"decoder_norm": True, "residual_norm_reference": 30.0},
        {"decoder_norm": 1e-320, "residual_norm_reference": 1e308},  # the ratio overflows
    ],
)
def test_a_non_finite_scale_falls_back(block: dict[str, Any] | None) -> None:
    facts = {"max_activation": 10.0, "steering_scale": block}
    assert strengths.scale_of(facts) is None
    assert strengths.ladder(facts, "more") == ([0.5, 1.0, 1.5, 2.5, 4.0], "max_activation_fraction")


async def _swept_with(st: Steering) -> Any:
    async with Session(st) as s:
        first = await s.call("miassist_steering_try", {"feature": "evalfx-feat-1", "prompt": "Hi."})
        payload = s.log("miworkbench", "POST", FILE)[0].body["payload"]
        s.s.approve()
        done = await s.call(
            "miassist_steering_try",
            {
                "feature": "evalfx-feat-1",
                "prompt": "Hi.",
                "approval_id": first.structured_content["approval"]["id"],
            },
        )
        return payload, data(done)


@pytest.mark.finding("F9")
async def test_a_sweep_on_a_measured_feature_is_relative_and_shows_the_returned_push() -> None:
    pushes = [0.025, 0.05, 0.1, 0.2, None]
    payload, got = await _swept_with(Steering(steering_scale=SCALE_60, relative_pushes=pushes))
    assert payload["strength_values"] == [1.5, 3.0, 6.0, 12.0, 24.0]
    assert got["strength_unit"] == "relative_push" and "strength_note" not in got
    # the returned value, never recomputed (W-1): 0.025 is not 1.5 x 0.5 / 30 rounded anew
    assert [r["relative_push"] for r in got["results"]] == pushes
    assert "relative push 0.025, as miWorkbench measured it" in got["summary"]
    assert "Strength 24.0: " in got["summary"]  # no push returned: the plain row


@pytest.mark.finding("F9")
async def test_a_sweep_without_a_scale_says_so() -> None:
    payload, got = await _swept_with(
        Steering(steering_scale={"decoder_norm": 0.5, "residual_norm_reference": None})
    )
    assert payload["strength_values"] == [0.5, 1.0, 1.5, 2.5, 4.0]
    assert got["strength_unit"] == "max_activation_fraction"
    assert got["strength_note"] == "no_steering_scale"
    assert "no measured steering scale" in got["summary"]
    assert all(r["relative_push"] is None for r in got["results"])
