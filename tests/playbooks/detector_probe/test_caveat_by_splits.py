"""The caveat keys on splits, not on the argument (ENH-018 008 FPRD FR-008.11, .12, .18; FTASKS
7.1; FTID section 5, trap T11).

Reproduces finding N2 (``shared_split = not args.get("split_calibration")``: an explicit
``split_calibration`` equal to the test split got no caveat) and pins mutation P1 (the flag never
set) through the tool: the journey drives ``miassist_detector_data`` and reads the caveat from the
verdict text. F5's words: the caveat names the calibration size and never says "flattered".
"""

from __future__ import annotations

from typing import Any

import pytest

from miassist.guidance.loader import Guidance
from miassist.playbooks._shared.calm import words
from miassist.playbooks.detector_probe import verdict
from tests.playbooks.detector_probe.fakes import KEY, World
from tests.playbooks.detector_probe.journey import journey
from tests.support.memory_store import MemoryStore

G = Guidance()
REPO = "evalfx/refund-messages"
ARGS: dict[str, Any] = {
    "key": KEY,
    "route": "my_labelled_data",
    "hf_repo": REPO,
    "split_train": "train",
    "split_test": "test",
    "text_column": "text",
    "label_column": "label",
    "positive_values": ["refund"],
}
NEGATIVES = 640
CAVEAT_MARK = "equals the target by construction"


def say(key: str, **slots: Any) -> str:
    return words(G, "detector-probe", key, **slots)


def ready_world() -> World:
    world = World()
    world.behaviours[KEY] = {"key": KEY, "positive_meaning": "asks for money back"}
    world.hub[REPO] = {"private": False, "gated": False, "licence": "cc-by-4.0", "bytes": 1000}
    world.labels = {}
    return world


def state_of(store: MemoryStore) -> dict[str, Any]:
    """The journey's one progress row for KEY."""
    rows = [v["state"] for k, v in store.progresses.items() if k[1:] == ("detector-probe", KEY)]
    assert len(rows) == 1, store.progresses
    return rows[0]


def views_posted(j: Any) -> list[Any]:
    return [
        r.body
        for r in j.fakes["miworkbench"].requests
        if r.method == "POST" and r.path == "/api/v1/probe-monitors/datasets"
    ]


def evaluated(world: World) -> None:
    """A finished run and a report with an evaluation on every registered view."""
    world.runs["evalfx-run-1"] = {
        "id": "evalfx-run-1",
        "status": "completed",
        "selection": {"selected": "evalfx-probe-1"},
    }
    world.behaviours[KEY]["runs"] = [{"id": "evalfx-run-1", "status": "completed"}]
    world.reports["evalfx-probe-1"] = {
        "probe": {"id": "evalfx-probe-1", "rung": 1, "target_fpr": 0.01, "realised_fpr": 0.01},
        "calibration_size": {"n_negatives": NEGATIVES},
        "evaluations": [
            {"dataset_id": v["id"], "metrics": {"scored": True, "ci": {"low": 0.9}}}
            for v in world.views
        ],
    }


def verdict_text(split_calibration: str | None) -> tuple[str, dict[str, Any]]:
    world = ready_world()
    args = dict(ARGS)
    if split_calibration is not None:
        args["split_calibration"] = split_calibration
    with journey(world=world, everyday_text_repo=REPO) as j:
        doc = j.data("miassist_detector_data", args)
        assert doc["data"]["data_ready"] is True
        evaluated(world)
        judged = j.data("miassist_detector_verdict", {"key": KEY})
    assert judged["data"]["state"] == "judged"
    return judged["explain"]["what_happened"], judged


@pytest.mark.finding("N2")
@pytest.mark.finding("N5")
@pytest.mark.parametrize(
    "split_calibration,caveat",
    [(None, True), ("test", True), ("validation", False)],
)
def test_the_caveat_reaches_the_verdict_from_the_tool_call(
    split_calibration: str | None, caveat: bool
) -> None:
    text, _ = verdict_text(split_calibration)
    assert (CAVEAT_MARK in text) is caveat, text
    assert "flattered" not in text, text
    if caveat:
        assert f"{NEGATIVES} negatives" in text


@pytest.mark.finding("N2")
def test_calibrating_on_the_train_split_is_refused_before_any_view() -> None:
    with journey(world=ready_world(), everyday_text_repo=REPO) as j:
        result = j.call("miassist_detector_data", {**ARGS, "split_calibration": "train"})
        posted = views_posted(j)
    text = result["content"][0]["text"]
    assert result["isError"] and text.startswith("calibration_split_is_train:"), text
    assert posted == []


@pytest.mark.finding("N2")
def test_no_shared_split_is_written_and_a_caveat_rule_is() -> None:
    store = MemoryStore()
    with journey(world=ready_world(), store=store, everyday_text_repo=REPO) as j:
        j.data("miassist_detector_data", {**ARGS, "split_calibration": "test"})
    state = state_of(store)
    assert "shared_split" not in state
    assert state.get("caveat_rule") == "splits/2"


@pytest.mark.finding("N2")
def test_a_stored_shared_split_on_disjoint_splits_is_ignored() -> None:
    """T11: old rows keep ``shared_split``; the verdict no longer reads it."""
    world, store = ready_world(), MemoryStore()
    with journey(world=world, store=store, everyday_text_repo=REPO) as j:
        j.data("miassist_detector_data", {**ARGS, "split_calibration": "validation"})
        state_of(store)["shared_split"] = True
        evaluated(world)
        judged = j.data("miassist_detector_verdict", {"key": KEY})
    text = judged["explain"]["what_happened"]
    assert CAVEAT_MARK not in text and "flattered" not in text, text


@pytest.mark.finding("N2")
def test_split_caveat_compares_splits_not_view_ids() -> None:
    shared = {
        "test": {"id": "v1", "split": "test", "role": "test"},
        "calibration": {"id": "v2", "split": "test", "role": "calibration"},
    }
    disjoint = {**shared, "calibration": {"id": "v2", "split": "validation", "role": "calibration"}}
    assert verdict.split_caveat(shared) == "shared_with_test"
    assert verdict.split_caveat(disjoint) is None
    assert verdict.split_caveat({}) is None


@pytest.mark.finding("F5")
def test_the_caveat_words_name_the_negatives_and_never_say_flattered() -> None:
    text = say("verdict.caveat", negatives=NEGATIVES)
    assert str(NEGATIVES) in text and CAVEAT_MARK in text
    assert "flatter" not in text.lower()


@pytest.mark.finding("N2")
@pytest.mark.parametrize("cal", [" train", "train "])
def test_a_padded_train_split_is_refused_too(cal: str) -> None:
    with journey(world=ready_world(), everyday_text_repo=REPO) as j:
        result = j.call("miassist_detector_data", {**ARGS, "split_calibration": cal})
        posted = views_posted(j)
    text = result["content"][0]["text"]
    assert result["isError"] and text.startswith("calibration_split_is_train:"), text
    assert posted == []
