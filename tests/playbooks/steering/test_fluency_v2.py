"""Fluency rule v2, ``miassist.fluency/2`` (008 FR-008.1, .2, .3; FTID section 2, traps T2-T5).

Cases from the findings (ENH-018 ``research/miAssist-findings.md`` F1, F2 and F3): token soup,
loops, unspaced scripts, short and numeric replies; a baseline that already fails; the order of
the results. TTR no longer decides.
"""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from miassist.guidance.loader import Guidance
from miassist.playbooks.steering import fluency

GOOD = "The weather today is mild, with a light breeze from the west and some cloud later on."
LOW = " ".join(["I love the sunny day."] * 8)
SENTENCE = (
    "the old harbour town wakes slowly as fishing boats return with their nets full of silver"
)
SOUP = "Ναι 東京 привет שלום مرحبا données Καλη 大阪 мир עולם سلام mañana λόγος 京都 дом ספר كتاب"
CHINESE = "今天天气很好，我们去公园散步吧。"
JAPANESE = "今日はとても良い天気ですね。"
SHORT = "Paris is the capital."
NUMERIC = "The readings were 12, 15, 12, 18, 15, 12, 20, 15, 18 and 12 across the ten days."
#: TTR 5/18 = 0.28 with no repeated trigram: rule 1 failed it, rule 2 passes it (M3's control).
PAIRS = "Scores: 1 2 1 3 1 4 1 5 2 3 2 4 2 5 3 4 3 5."
#: Two scripts, both in the prompt: soup only if the prompt is not context (T4).
BILINGUAL_PROMPT = "How do you say hello in Russian? Привет?"
BILINGUAL = "In Russian you say привет, which sounds friendly and warm to most people."
GPL = Path("/usr/share/common-licenses/GPL-3")


@pytest.mark.finding("F1")
@pytest.mark.parametrize(
    "reply,reason",
    [
        (SOUP, "script_mix"),
        (" ".join([SENTENCE] * 3), "loop"),
        (" ".join(["it rains on the hill."] * 8), "loop"),
        ("", "empty"),
        ("  ...  ", "empty"),
    ],
    ids=["soup", "loop-x3", "loop-x8", "empty", "punctuation-only"],
)
def test_collapsed_replies(reply: str, reason: str) -> None:
    j = fluency.judge(reply)
    assert (j.fluent, j.reason) == (False, reason)


@pytest.mark.finding("F1")
@pytest.mark.parametrize(
    "reply",
    [CHINESE, JAPANESE, SHORT, NUMERIC, PAIRS, GOOD],
    ids=["zh", "ja", "short", "numeric", "low-ttr", "en"],
)
def test_fluent_replies(reply: str) -> None:
    j = fluency.judge(reply)
    assert (j.fluent, j.reason) == (True, None)


@pytest.mark.finding("F1")
def test_unspaced_scripts_count_each_character() -> None:
    """Q2, trap T2: each Han or kana character is a unit; combining marks stay inside a word."""
    assert len(fluency.units(CHINESE)) == 14
    assert fluency.units("नमस्ते दुनिया") == ["नमस्ते", "दुनिया"]
    assert fluency.units("don't stop") == ["don't", "stop"]


@pytest.mark.finding("F1")
def test_one_new_script_is_a_language_change_not_a_collapse() -> None:
    """Q3: a reply wholly in one new script is flagged, not failed; the prompt is context (T4)."""
    j = fluency.judge(CHINESE, "Tell me about the weather.")
    assert j.fluent and j.language_changed and j.scripts_new == ("CJK",)
    same = fluency.judge(CHINESE, "今天天气怎么样？")
    assert same.fluent and not same.language_changed and same.scripts_new == ()
    latin = fluency.judge(GOOD, "Расскажи о погоде.")
    assert latin.fluent and latin.language_changed


@pytest.mark.finding("F1")
def test_two_new_scripts_are_soup() -> None:
    j = fluency.judge("Hello мир and שלום friends of the town", "Hello")
    assert (j.fluent, j.reason) == (False, "script_mix")


@pytest.mark.finding("F1")
def test_unnamed_characters_are_not_counted() -> None:
    """T3: an unassigned code point has no name; it is skipped, not raised on."""
    assert fluency.script_of("\U000e0fff") is None
    assert fluency.judge("hello there \U000e0fff friend").fluent


@pytest.mark.finding("F1")
@pytest.mark.skipif(not GPL.exists(), reason="the GPL-3 text is not on this host")
def test_ordinary_english_never_collapses() -> None:
    """400 windows of 72 words of the GPL-3 text: none collapsed (FR-008.1 AC)."""
    words = GPL.read_text(encoding="utf-8").split()
    rng = random.Random(0)
    for _ in range(400):
        i = rng.randrange(0, len(words) - 72)
        assert fluency.judge(" ".join(words[i : i + 72])).fluent


@pytest.mark.finding("F1")
def test_the_stated_rule_is_the_rule_applied() -> None:
    assert fluency.RULE == "miassist.fluency/2" and fluency.LOOP_AT == 0.5
    text = Guidance().playbooks["steering"].texts["verdict.rule"]
    assert "miassist.fluency/2" in text and "half" in text and "provisional" in text


# -- F2: the baseline is used -------------------------------------------------------------------


@pytest.mark.finding("F2")
@pytest.mark.parametrize(
    "baseline,usable,base_ok", [(GOOD, 1.0, True), (None, 1.0, None), (LOW, None, False)]
)
def test_the_baseline_decides_whether_the_sweep_can_be_judged(
    baseline: str | None, usable: float | None, base_ok: bool | None
) -> None:
    v = fluency.verdict(baseline, [(1.0, GOOD), (2.0, LOW)])
    assert v.usable == usable and v.baseline_fluent is base_ok
    assert len(v.rows) == 2  # rows are judged for display either way
    if base_ok is False:
        assert v.first_collapse is None


@pytest.mark.finding("F2")
def test_the_prompt_is_the_baselines_context() -> None:
    """T4: a Russian prompt with an English unsteered reply is not soup."""
    v = fluency.verdict(GOOD, [(1.0, GOOD)], prompt="Расскажи о погоде.")
    assert v.baseline_fluent is True and v.usable == 1.0
    both = fluency.verdict(BILINGUAL, [(1.0, BILINGUAL)], prompt=BILINGUAL_PROMPT)
    assert both.baseline_fluent is True and both.usable == 1.0
    assert fluency.verdict(BILINGUAL, [(1.0, BILINGUAL)]).baseline_fluent is False


# -- F3: order does not matter ------------------------------------------------------------------


@pytest.mark.finding("F3")
@pytest.mark.parametrize(
    "results",
    [
        [(1.0, GOOD), (2.0, GOOD), (4.0, LOW)],
        [(4.0, LOW), (2.0, GOOD), (1.0, GOOD)],
        [(2.0, GOOD), (4.0, LOW), (1.0, GOOD)],
    ],
    ids=["ascending", "descending", "shuffled"],
)
def test_order_does_not_matter(results: list[tuple[float, str]]) -> None:
    v = fluency.verdict(None, results)
    assert (v.usable, v.first_collapse) == (2.0, 4.0)


@pytest.mark.finding("F3")
def test_a_fluent_reply_past_the_first_collapse_is_not_usable() -> None:
    v = fluency.verdict(None, [(1.0, GOOD), (2.0, LOW), (4.0, GOOD)])
    assert (v.usable, v.first_collapse) == (1.0, 2.0)


@pytest.mark.finding("F3")
def test_a_negative_ladder_is_sorted_by_size() -> None:
    v = fluency.verdict(None, [(-4.0, LOW), (-1.0, GOOD), (-2.0, GOOD)])
    assert (v.usable, v.first_collapse) == (-2.0, -4.0)
