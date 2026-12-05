import logging

import pytest
from fastapi.testclient import TestClient

from coach.ai.hassaniya import HassaniyaExample, check_examples, load_examples
from coach.main import create_app
from tests.conftest import make_settings


def _write(tmp_path, text):
    f = tmp_path / "ex.yaml"
    f.write_text(text)
    return f


def test_malformed_examples_give_a_clear_error(tmp_path):
    f = _write(tmp_path, "- question: q\n  answer: a\n")
    with pytest.raises(ValueError, match=r"item 1.*phrase_to_try"):
        load_examples(f)
    with pytest.raises(ValueError, match="list"):
        load_examples(_write(tmp_path, "question: q\n"))


def test_check_examples_warns_when_none_reviewed(caplog):
    with caplog.at_level(logging.WARNING, logger="coach.ai.hassaniya"):
        check_examples([])
    assert "no reviewed" in caplog.text
    caplog.clear()
    ex = [HassaniyaExample("q", "a", "p", False)]
    with caplog.at_level(logging.WARNING, logger="coach.ai.hassaniya"):
        check_examples(ex)
    assert "1 unreviewed" in caplog.text and "no reviewed" in caplog.text


def test_check_examples_quiet_when_all_reviewed(caplog):
    with caplog.at_level(logging.WARNING, logger="coach.ai.hassaniya"):
        check_examples([HassaniyaExample("q", "a", "p", True)])
    assert caplog.text == ""


def test_startup_loads_examples_once_and_warns(caplog):
    app = create_app(make_settings())
    with caplog.at_level(logging.INFO, logger="coach"), TestClient(app):
        pass
    assert app.state.hassaniya_examples == []
    assert "no reviewed Hassaniya examples" in caplog.text
    assert "seeded" in caplog.text


def test_help_uses_the_cached_examples(monkeypatch):
    import coach.ai.llm as llm_mod
    from coach.ai.llm import ClaudeLLM

    ex = [HassaniyaExample("q", "a", "p", True)]
    seen = {}
    monkeypatch.setattr(
        llm_mod.prompts, "help_prompt", lambda ctx, e: seen.setdefault("e", e) or ""
    )
    monkeypatch.setattr(ClaudeLLM, "_call", lambda self, *a, **k: (None, 0.0))
    from tests.test_llm import ctx

    ClaudeLLM(make_settings(), examples=ex).help_reply(ctx(), "q")
    assert seen["e"] is ex


@pytest.mark.parametrize("field", ["coach_model", "tutor_model"])
def test_unknown_model_fails_at_startup(field):
    with pytest.raises(ValueError, match=r"nope-model.*MODEL_PRICES"):
        create_app(make_settings(**{field: "nope-model"}))


def test_coach_logger_gets_an_info_handler_when_root_is_unconfigured(monkeypatch):
    coach_log = logging.getLogger("coach")
    monkeypatch.setattr(coach_log, "handlers", [])
    monkeypatch.setattr(coach_log, "level", logging.NOTSET)
    monkeypatch.setattr(logging.getLogger(), "handlers", [])
    create_app(make_settings())
    create_app(make_settings())  # idempotent: no second handler
    assert len(coach_log.handlers) == 1
    assert coach_log.isEnabledFor(logging.INFO)
