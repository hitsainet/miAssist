"""What was computed before the ENH-018 fixes, for one key (008 FR-008.20; FTID section 7).

Each provider reads one playbook's progress rows for the caller's key and returns an item per row
computed before a fix: a cluster profile saved without ``chosen.rule``, a detector row holding the
old ``shared_split`` flag and no ``caveat_rule``. Items carry ids, fix ids and dates only, never
text the person typed (FTDD section 9). 009 appends its own providers to ``PROVIDERS``.

Profiles saved without a key have no row and cannot be attributed (miWorkbench records no creating
agent on a cluster profile; 008 controls 1.4), so they are not listed.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from datetime import date, datetime
from typing import Any

from miassist import fixes
from miassist.store.degrading import Store

Item = dict[str, Any]
Provider = Callable[[Store, str, Callable[[str], str]], Awaitable[list[Item]]]


def _day(value: Any) -> str | None:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return None


async def steering_profiles(store: Store, key_hash: str, why: Callable[[str], str]) -> list[Item]:
    out: list[Item] = []
    for row in await store.progress_rows(key_hash, "steering"):
        state = row.get("state") or {}
        chosen = state.get("chosen") if isinstance(state, Mapping) else None
        if not isinstance(chosen, Mapping) or not chosen.get("profile_id") or chosen.get("rule"):
            continue
        out.append(
            {
                "kind": "cluster_profile",
                "id": str(chosen["profile_id"]),
                "label": row.get("subject") or "",
                "fix_ids": list(fixes.PROFILE_BEFORE),
                "computed_before": _day(row.get("updated_at")),
                "next": {"tool": "miassist_steering_try", "args": {}, "why": why("rerun_profile")},
            }
        )
    return out


async def detector_caveats(store: Store, key_hash: str, why: Callable[[str], str]) -> list[Item]:
    out: list[Item] = []
    for row in await store.progress_rows(key_hash, "detector-probe"):
        state = row.get("state")
        if not isinstance(state, Mapping) or "shared_split" not in state:
            continue
        if state.get("caveat_rule"):
            continue
        subject = row.get("subject") or ""
        out.append(
            {
                "kind": "detector_caveat",
                "id": subject,
                "label": subject,
                "fix_ids": list(fixes.CAVEAT_BEFORE),
                "computed_before": _day(row.get("updated_at")),
                "next": {
                    "tool": "miassist_detector_verdict",
                    "args": {"key": subject},
                    "why": why("rerun_caveat"),
                },
            }
        )
    return out


PROVIDERS: list[Provider] = [steering_profiles, detector_caveats]


async def rerun_items(
    store: Store, key_hash: str, why: Callable[[str], str]
) -> tuple[list[Item], list[str]]:
    """Every provider's items for ``key_hash``; ``notes`` says when progress is not remembered."""
    items: list[Item] = []
    for provider in PROVIDERS:
        items += await provider(store, key_hash, why)
    # A degrading store answers ``[]`` while down (degrade by name): say so rather than "none".
    if not getattr(store, "available", True):
        return [], ["progress_not_remembered"]
    return items, []
