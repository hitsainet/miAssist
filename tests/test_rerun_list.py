"""The re-run list (008 FR-008.20; FTASKS 10.1): ``miassist_rerun_list`` and the ``/p/{key}``
section list, for the caller's key only, what was computed before the ENH-018 fixes."""

from __future__ import annotations

import hashlib
from typing import Any

from miassist.playbooks import rerun
from tests.support.app_factory import client
from tests.support.http_mcp import call_tool, rpc
from tests.support.memory_store import MemoryStore

K1 = "abcdefghijklmnopqrstuvwxyz"
K2 = "zyxwvutsrqponmlkjihgfedcba"
H1 = hashlib.sha256(K1.encode()).hexdigest()
H2 = hashlib.sha256(K2.encode()).hexdigest()


def seeded() -> MemoryStore:
    store = MemoryStore()
    p = store.progresses
    # Pre-fix: a saved profile with no rule; a detector row with the old flag and no caveat rule.
    p[(H1, "steering", "sunny")] = {
        "playbook_version": 1,
        "state": {"chosen": {"profile_id": "cp-old"}},
    }
    p[(H1, "detector-probe", "pii")] = {
        "playbook_version": 1,
        "state": {"shared_split": True, "views": {}},
    }
    # After the fixes: neither is listed.
    p[(H1, "steering", "rainy")] = {
        "playbook_version": 1,
        "state": {"chosen": {"profile_id": "cp-new", "rule": "miassist.fluency/2"}},
    }
    p[(H1, "detector-probe", "ssn")] = {
        "playbook_version": 1,
        "state": {"shared_split": True, "caveat_rule": "splits/2"},
    }
    # A try row (no profile) is not a saved profile.
    p[(H1, "steering", "evalfx-feat-1")] = {
        "playbook_version": 1,
        "state": {"chosen": {"task_id": "t"}},
    }
    # Another key's pre-fix row never shows.
    p[(H2, "steering", "theirs")] = {
        "playbook_version": 1,
        "state": {"chosen": {"profile_id": "cp-x"}},
    }
    return store


class Counting(MemoryStore):
    def __init__(self, base: MemoryStore) -> None:
        super().__init__()
        self.progresses = base.progresses
        self.row_calls: list[tuple[str, str]] = []

    async def progress_rows(self, key_hash: str, playbook_id: str) -> list[dict[str, Any]]:
        self.row_calls.append((key_hash, playbook_id))
        return await super().progress_rows(key_hash, playbook_id)


def test_a_key_sees_its_pre_fix_profile_and_detector_row() -> None:
    store = Counting(seeded())
    with client(store=store) as c:
        got = call_tool(c, f"/p/{K1}/mcp", "miassist_rerun_list")["structuredContent"]
    items = got["data"]["items"]
    assert [(i["kind"], i["id"]) for i in items] == [
        ("cluster_profile", "cp-old"),
        ("detector_caveat", "pii"),
    ]
    profile, caveat = items
    assert profile["fix_ids"] == ["ENH-018/008/F1", "ENH-018/008/F3", "ENH-018/008/F9"]
    assert profile["next"]["tool"] == "miassist_steering_try" and profile["label"] == "sunny"
    assert caveat["fix_ids"] == ["ENH-018/008/N2"]
    assert caveat["next"] == {
        "tool": "miassist_detector_verdict",
        "args": {"key": "pii"},
        "why": caveat["next"]["why"],
    }
    assert caveat["next"]["why"]
    assert got["next_steps"] == [profile["next"], caveat["next"]]
    # Wiring: one read per provider, for this key only, and nothing written.
    assert store.row_calls == [(H1, "steering"), (H1, "detector-probe")]
    assert store.write_calls == 0


def test_without_a_key_nothing_is_read() -> None:
    store = Counting(seeded())
    with client(store=store) as c:
        got = call_tool(c, "/mcp", "miassist_rerun_list")["structuredContent"]["data"]
    assert got["items"] == [] and got["remembered"] is False and store.row_calls == []


def test_store_down_says_so() -> None:
    with client(store=MemoryStore(down=True)) as c:
        got = call_tool(c, f"/p/{K1}/mcp", "miassist_rerun_list")["structuredContent"]
    assert got["unavailable"] == "settings_store"
    assert got["data"]["notes"] == ["progress_not_remembered"]


def test_live_registry() -> None:
    with client() as c:
        tools = {t["name"]: t for t in rpc(c, "/mcp", "tools/list")["tools"]}
    tool = tools["miassist_rerun_list"]
    assert tool["annotations"]["readOnlyHint"] is True
    assert tool["annotations"]["destructiveHint"] is False
    assert set(tool["inputSchema"].get("properties") or {}) == set()


def test_page_lists_the_items_and_hides_the_section_when_none() -> None:
    with client(store=seeded()) as c:
        page = c.get(f"/p/{K1}").text
        empty = c.get("/p/bbbbbbbbbbbbbbbbbbbbbbbbbb").text
    assert "Computed before the ENH-018 fixes" in page
    assert "cp-old" in page and "ENH-018/008/N2" in page and "miassist_detector_verdict" in page
    assert "cp-new" not in page and "cp-x" not in page
    assert 'id="rerun"' not in empty


def test_providers_are_both_registered() -> None:
    assert rerun.PROVIDERS == [rerun.steering_profiles, rerun.detector_caveats]
