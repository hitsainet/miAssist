"""Every miServer hint name maps (001 FTASKS 4.6)."""

from __future__ import annotations

import json
from pathlib import Path

from miassist.results.miserver_hints import load_hints, next_from_hint

VENDORED = Path(__file__).resolve().parents[2] / "docs/schemas/next-tool-hints.json"

#: Hint names on miWorkbench's own surface rather than ``miserver_*`` relays: miServer's
#: ``next_tools.MIWORKBENCH_NATIVE`` (056-2, FR-056.46). Exactly these may lack the prefix.
MIWORKBENCH_NATIVE = frozenset({"start_barrier_acceptance", "export_probe_definition"})


def test_every_hint_mapped() -> None:
    names = json.loads(VENDORED.read_text())["next_tools"]
    hints = load_hints()
    assert names and len(names) == len(set(names))  # count derives from the vendored file
    assert set(names) <= set(hints)
    for name in names:
        mapped = next_from_hint(name, hints)
        assert mapped, name
        if isinstance(mapped, dict):
            assert mapped["tool"].startswith("miassist_")
        else:
            # FR-19: plain words never pass another server's tool name on, native ones included.
            assert "miserver_" not in mapped
            assert not any(other in mapped for other in names), name


def test_only_the_declared_native_names_lack_the_prefix() -> None:
    names = set(json.loads(VENDORED.read_text())["next_tools"])
    assert {n for n in names if not n.startswith("miserver_")} == MIWORKBENCH_NATIVE
    assert MIWORKBENCH_NATIVE <= names
