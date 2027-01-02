"""The glossary says what the rules now are (008 FR-008.23; FTASKS 13.1, 13.6)."""

from __future__ import annotations

import pytest

from miassist.guidance.loader import Guidance


@pytest.mark.finding("F1")
def test_fluent_names_rule_v2_and_ttr_is_historical() -> None:
    glossary = Guidance().glossary
    fluent = glossary["fluent"].plain
    assert "miassist.fluency/2" in fluent and "loop" in fluent and "provisional" in fluent
    assert "type-token" not in fluent.lower()
    assert "no longer" in glossary["type-token-ratio"].plain


@pytest.mark.finding("F9")
def test_relative_push_is_defined_and_linked_from_the_strength() -> None:
    glossary = Guidance().glossary
    assert "relative-push" in glossary["steering-strength"].see_also
    assert "shows the value it returns" in glossary["relative-push"].plain
    assert "measured steering scale" in glossary["max-activation"].plain
