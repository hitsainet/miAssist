"""Sweep wiring (008 FR-008.2, .4, .5, .18; findings N1, N3, F2; FTID section 4).

N1: a "less" sweep read later lost its direction, so the gentler step turned the feature UP and the
save name ended ``-more``. P2 (the gentle ladder ignores direction) survived the whole suite.
"""

from __future__ import annotations

from typing import Any

import pytest

from tests.playbooks.steering.fake import COLLAPSED, FLUENT, Steering
from tests.playbooks.steering.support import Session, data

FILE = "/api/v1/mcp/approvals"
PROMPT = "Tell me about the day."


async def _read_later(st: Steering, *, keep_direction: bool) -> tuple[dict[str, Any], Any]:
    """Run the findings' N1 journey; return the read-later step and the answer after reading."""
    async with Session(st) as s:
        args = {"feature": "evalfx-feat-1", "prompt": PROMPT, "direction": "less"}
        first = await s.call("miassist_steering_try", args)
        s.s.approve()
        running = await s.call(
            "miassist_steering_try",
            {**args, "approval_id": first.structured_content["approval"]["id"]},
        )
        later = running.structured_content["next_steps"][0]
        s.s.task_states = ["success"]
        step_args = dict(later["args"])
        if not keep_direction:
            step_args.pop("direction", None)
        done = await s.call(later["tool"], step_args)
    return later, done


@pytest.mark.finding("N1")
@pytest.mark.finding("N5")
@pytest.mark.parametrize("keep_direction", [True, False], ids=["step-as-given", "no-direction"])
async def test_a_less_sweep_read_later_offers_a_gentler_less_sweep(keep_direction: bool) -> None:
    st = Steering(sweep_texts=[COLLAPSED] * 5, task_states=["started"] * 40 + ["success"])
    later, done = await _read_later(st, keep_direction=keep_direction)
    assert later["args"]["direction"] == "less"
    nxt = done.structured_content["next_steps"][0]
    assert nxt["tool"] == "miassist_steering_try"
    assert nxt["args"]["strengths"] and all(x < 0 for x in nxt["args"]["strengths"])


@pytest.mark.finding("N1")
@pytest.mark.parametrize("keep_direction", [True, False], ids=["step-as-given", "no-direction"])
async def test_a_less_sweep_read_later_saves_under_a_less_name(keep_direction: bool) -> None:
    st = Steering(sweep_texts=[FLUENT] * 5, task_states=["started"] * 40 + ["success"])
    _, done = await _read_later(st, keep_direction=keep_direction)
    nxt = done.structured_content["next_steps"][0]
    assert nxt["tool"] == "miassist_steering_save"
    assert nxt["args"]["name"].endswith("-less") and nxt["args"]["features"][0]["strength"] < 0


# -- N3: seeded ---------------------------------------------------------------------------------


@pytest.mark.finding("N3")
async def test_the_sweep_and_the_combined_check_are_seeded() -> None:
    async with Session(Steering()) as s:
        await s.call("miassist_steering_try", {"feature": "evalfx-feat-1", "prompt": "Hi."})
        await s.call(
            "miassist_steering_save",
            {
                "name": "pair",
                "prompt": "Hi.",
                "features": [
                    {"feature": "evalfx-feat-1", "strength": 1.0},
                    {"feature": "evalfx-feat-2", "strength": 0.5},
                ],
            },
        )
        sweep, combined = s.log("miworkbench", "POST", FILE)
    assert sweep.body["payload"]["generation_params"]["seed"] == 0
    assert combined.body["payload"]["generation_params"]["seed"] == 0


# -- F2: the baseline -----------------------------------------------------------------------------


async def _swept(st: Steering, prompt: str = PROMPT) -> Any:
    async with Session(st) as s:
        first = await s.call(
            "miassist_steering_try", {"feature": "evalfx-feat-1", "prompt": prompt}
        )
        s.s.approve()
        return await s.call(
            "miassist_steering_try",
            {
                "feature": "evalfx-feat-1",
                "prompt": prompt,
                "approval_id": first.structured_content["approval"]["id"],
            },
        )


@pytest.mark.finding("F2")
async def test_a_collapsed_baseline_cannot_be_judged() -> None:
    done = await _swept(Steering(sweep_texts=[COLLAPSED] * 5, unsteered_text=COLLAPSED))
    got = data(done)
    assert got["state"] == "baseline_not_fluent" and got["usable_strength"] is None
    (nxt,) = done.structured_content["next_steps"]
    assert nxt["tool"] == "miassist_steering_try" and "strengths" not in nxt["args"]
    assert "prompt" not in nxt["args"]  # a different prompt is the person's to write


@pytest.mark.finding("F2")
@pytest.mark.finding("N3")
async def test_the_sweep_answer_names_its_rule_and_unit() -> None:
    got = data(await _swept(Steering()))
    assert got["state"] == "swept" and got["rule"] == "miassist.fluency/2"
    assert got["strength_unit"] == "max_activation_fraction"
    assert got["results"][0]["measures"]["loop_share"] == 0.0
    assert got["results"][2]["reason"] == "loop"
    assert "ttr" not in got["results"][0]
    assert "fixed seed" in got["summary"]
    assert got["fixes"] == [f"ENH-018/008/{i}" for i in ("F1", "F2", "F3", "N1", "N3", "F9")]


@pytest.mark.finding("F2")
async def test_a_combined_check_with_a_collapsed_baseline_saves_nothing() -> None:
    features = [
        {"feature": "evalfx-feat-1", "strength": 1.0},
        {"feature": "evalfx-feat-2", "strength": 0.5},
    ]
    async with Session(Steering(baseline_text=COLLAPSED)) as s:
        first = await s.call(
            "miassist_steering_save", {"name": "pair", "features": features, "prompt": "Hi."}
        )
        s.s.approve()
        done = await s.call(
            "miassist_steering_save",
            {
                "name": "pair",
                "features": features,
                "prompt": "Hi.",
                "approval_id": first.structured_content["approval"]["id"],
            },
        )
        posts = s.log("miworkbench", "POST", "/api/v1/cluster-profiles")
    assert done.is_error and done.content[0].text.startswith("baseline_not_fluent:")
    assert posts == []


@pytest.mark.finding("F9")
async def test_a_saved_strength_keeps_three_significant_figures() -> None:
    """T6: the save rounded to 2 decimals, so 0.0156 saved as 0.02 and the combined check of
    the swept value reported ``combined_mismatch``."""
    async with Session(Steering()) as s:
        await s.call(
            "miassist_steering_save",
            {"name": "tiny", "features": [{"feature": "evalfx-feat-1", "strength": 0.0156}]},
        )
        (post,) = s.log("miworkbench", "POST", "/api/v1/cluster-profiles")
    assert post.body["members"][0]["strength"] == 0.0156


@pytest.mark.finding("F2")
async def test_the_sweep_judges_the_baseline_with_the_prompt_as_context() -> None:
    """T4 through the tool: a bilingual baseline whose scripts the prompt used is fluent."""
    from tests.playbooks.steering.test_fluency_v2 import BILINGUAL, BILINGUAL_PROMPT

    st = Steering(sweep_texts=[BILINGUAL] * 5, unsteered_text=BILINGUAL)
    got = data(await _swept(st, BILINGUAL_PROMPT))
    assert got["state"] == "swept" and got["usable_strength"] == 4.0


@pytest.mark.finding("F9")
async def test_a_combined_check_matches_three_significant_figures() -> None:
    """T6 in ``_applied_matches``: a member at 0.0156 is the member the task applied."""
    features = [
        {"feature": "evalfx-feat-1", "strength": 0.0156},
        {"feature": "evalfx-feat-2", "strength": 0.5},
    ]
    async with Session(Steering()) as s:
        first = await s.call(
            "miassist_steering_save", {"name": "pair", "features": features, "prompt": "Hi."}
        )
        s.s.approve()
        done = await s.call(
            "miassist_steering_save",
            {
                "name": "pair",
                "features": features,
                "prompt": "Hi.",
                "approval_id": first.structured_content["approval"]["id"],
            },
        )
    assert not done.is_error and data(done)["state"] == "saved"
