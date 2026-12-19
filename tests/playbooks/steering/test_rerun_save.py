"""A cluster profile saved now records the rule it was judged under, so the re-run list (008
FR-008.20) does not list it; the save answer carries its fix ids."""

from __future__ import annotations

from miassist.playbooks import rerun
from tests.playbooks.steering.support import KEY_HASH, Session, data
from tests.support.memory_store import MemoryStore


async def test_a_profile_saved_now_records_its_rule_and_is_not_listed(
    keyed: MemoryStore,
) -> None:
    async with Session(store=keyed) as s:
        got = await s.call(
            "miassist_steering_save",
            {"name": "sunny", "features": [{"feature": "evalfx-feat-1", "strength": 1.0}]},
        )
    assert data(got)["state"] == "saved"
    assert data(got)["fixes"] == [
        "ENH-018/008/F1",
        "ENH-018/008/F2",
        "ENH-018/008/F3",
        "ENH-018/008/F9",
    ]
    chosen = keyed.progresses[(str(KEY_HASH), "steering", "sunny")]["state"]["chosen"]
    assert chosen["profile_id"] and chosen["rule"] == "miassist.fluency/2"
    items, _ = await rerun.rerun_items(keyed, str(KEY_HASH), lambda n: n)
    assert items == []
