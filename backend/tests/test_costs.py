import logging
from types import SimpleNamespace

import pytest

from coach.ai.hassaniya import HassaniyaExample, load_examples
from coach.costs import llm_cost, stt_cost, tts_cost
from tests.conftest import make_settings


def usage(i=1_000_000, o=100_000, cr=None, cw=None):
    return SimpleNamespace(
        input_tokens=i, output_tokens=o, cache_read_input_tokens=cr, cache_creation_input_tokens=cw
    )


def test_llm_cost_sonnet():
    assert llm_cost("claude-sonnet-5-5", usage()) == pytest.approx(3.00)


def test_llm_cost_haiku():
    assert llm_cost("claude-haiku-5-5", usage()) == pytest.approx(0.15)


def test_cache_tokens_priced():
    u = usage(0, 0, cr=1_000_000, cw=1_000_000)
    assert llm_cost("claude-sonnet-5-5", u) == pytest.approx(0.10 + 2.50)


def test_unknown_model_raises():
    with pytest.raises(KeyError):
        llm_cost("gpt-x", usage())


def test_stt_tts_cost():
    s = make_settings()
    assert stt_cost(60, s) == pytest.approx(0.0167)
    assert tts_cost(1_000_000, s) == pytest.approx(15.0)


def test_load_examples_warns_on_unreviewed(tmp_path, caplog):
    f = tmp_path / "ex.yaml"
    f.write_text(
        "- question: q1\n  answer: a1\n  phrase_to_try: p1\n  reviewed: false\n"
        "- question: q2\n  answer: a2\n  phrase_to_try: p2\n  reviewed: true\n"
    )
    with caplog.at_level(logging.WARNING):
        ex = load_examples(f)
    assert ex == [
        HassaniyaExample("q1", "a1", "p1", False),
        HassaniyaExample("q2", "a2", "p2", True),
    ]
    assert "unreviewed" in caplog.text


def test_default_examples_file_loads():
    assert load_examples() == []
