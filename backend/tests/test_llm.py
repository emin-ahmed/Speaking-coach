import os
from types import SimpleNamespace

import pytest

from coach.ai.context import ConversationContext, TurnView
from coach.ai.llm import ClaudeLLM, LLMError, LLMRefusal
from coach.ai.schemas import CoachReply, Correction, Feedback, HelpReply, Hint, PhraseGloss
from tests.conftest import make_settings


class StubMessages:
    def __init__(self, parsed, stop_reason="end_turn", model=None):
        self.parsed, self.stop_reason, self.model = parsed, stop_reason, model
        self.calls: list[dict] = []

    def parse(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(
            stop_reason=self.stop_reason,
            parsed_output=self.parsed(kw) if callable(self.parsed) else self.parsed,
            usage=SimpleNamespace(
                input_tokens=1000,
                output_tokens=100,
                cache_read_input_tokens=None,
                cache_creation_input_tokens=None,
            ),
            model=self.model or kw["model"],
        )


def stub_client(parsed, **kw):
    m = StubMessages(parsed, **kw)
    return SimpleNamespace(beta=SimpleNamespace(messages=m)), m


def ctx():
    return ConversationContext(
        "fr",
        "A2",
        "Banque",
        "Ouvrir un compte",
        "Conseiller",
        [TurnView(0, "coach", "coach", "Bonjour"), TurnView(1, "learner", "practice", "Salut")],
    )


def test_models_routed_per_call():
    s = make_settings()
    outputs = {
        CoachReply: CoachReply(reply="ok", scenario_complete=False),
        HelpReply: HelpReply(explanation="e", phrase_to_try="p", invite="i"),
        Hint: Hint(hint="h", gloss="g"),
        Feedback: Feedback(corrections=[], new_words=[]),
        PhraseGloss: PhraseGloss(gloss="g"),
    }
    client, m = stub_client(lambda kw: outputs[kw["output_format"]])
    llm = ClaudeLLM(s, client=client)
    llm.coach_reply(ctx())
    llm.help_reply(ctx(), "comment dire ?")
    llm.hint(ctx())
    llm.feedback(ctx())
    llm.gloss("bonjour", "fr")
    models = [c["model"] for c in m.calls]
    assert models == [s.coach_model, s.tutor_model, s.coach_model, s.tutor_model, s.coach_model]
    has_fb = ["fallbacks" in c for c in m.calls]
    assert has_fb == [False, True, False, True, False]
    assert m.calls[1]["betas"] == ["server-side-fallback-2026-07-01"]
    assert m.calls[1]["fallbacks"] == "default"
    assert "betas" not in m.calls[0]
    for c in m.calls:
        assert c["cache_control"] == {"type": "ephemeral"}
        assert "thinking" not in c
    assert [c["max_tokens"] for c in m.calls] == [4000, 4000, 4000, 16000, 4000]
    assert [c["output_config"]["effort"] for c in m.calls] == ["low", "low", "low", "medium", "low"]


def test_result_has_cost():
    client, _ = stub_client(CoachReply(reply="ok", scenario_complete=True))
    r = ClaudeLLM(make_settings(), client=client).coach_reply(ctx())
    assert r.value.scenario_complete is True
    assert r.cost_usd == pytest.approx(1000 * 0.10 / 1e6 + 100 * 0.50 / 1e6)


def test_cost_uses_response_model_when_priced():
    client, _ = stub_client(
        HelpReply(explanation="e", phrase_to_try="p", invite="i"), model="claude-sonnet-5"
    )
    r = ClaudeLLM(make_settings(), client=client).help_reply(ctx(), "q")
    assert r.cost_usd == pytest.approx(1000 * 2.0 / 1e6 + 100 * 10.0 / 1e6)


def test_refusal_raises():
    client, _ = stub_client(None, stop_reason="refusal")
    with pytest.raises(LLMRefusal):
        ClaudeLLM(make_settings(), client=client).coach_reply(ctx())


def test_feedback_truncated_to_five():
    corr = [
        Correction(
            turn_index=1, original=f"o{i}", corrected=f"c{i}", reason="r", category="grammar"
        )
        for i in range(8)
    ]
    client, _ = stub_client(Feedback(corrections=corr, new_words=[f"w{i}" for i in range(9)]))
    r = ClaudeLLM(make_settings(), client=client).feedback(ctx())
    assert len(r.value.corrections) == 5 and len(r.value.new_words) == 5


def test_refusal_is_an_llm_error():
    assert issubclass(LLMRefusal, LLMError)


def test_max_tokens_raises_llm_error():
    client, _ = stub_client(Feedback(corrections=[], new_words=[]), stop_reason="max_tokens")
    with pytest.raises(LLMError) as e:
        ClaudeLLM(make_settings(), client=client).feedback(ctx())
    assert not isinstance(e.value, LLMRefusal)


def test_missing_parsed_output_raises_llm_error():
    client, _ = stub_client(None)
    with pytest.raises(LLMError) as e:
        ClaudeLLM(make_settings(), client=client).coach_reply(ctx())
    assert not isinstance(e.value, LLMRefusal)


@pytest.mark.live
@pytest.mark.skipif(os.environ.get("RUN_LIVE") != "1", reason="set RUN_LIVE=1 for live API calls")
def test_live_coach_reply():
    r = ClaudeLLM(make_settings()).coach_reply(ctx())
    assert r.value.reply.strip()


def test_api_key_from_settings_reaches_client(monkeypatch):
    # A key set only in backend/.env lands in Settings, not os.environ: it must still reach the SDK.
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    llm = ClaudeLLM(make_settings(anthropic_api_key="sk-ant-from-settings"))
    assert llm.client.api_key == "sk-ant-from-settings"


def test_client_falls_back_to_sdk_credentials_without_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-from-env")
    llm = ClaudeLLM(make_settings())
    assert llm.client.api_key == "sk-ant-from-env"
