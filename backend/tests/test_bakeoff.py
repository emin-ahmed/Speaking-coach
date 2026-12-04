import pytest

from coach.ai.schemas import Feedback, HelpReply
from scripts import speech_bakeoff as b
from tests.fakes import FakeLLM, FakeTranscriber


def test_normalize():
    assert b.normalize("  Je  voudrais, L’eau!  ") == "je voudrais l'eau"
    assert b.normalize("Peut-être ? Oui.") == "peut-être oui"
    assert b.normalize("e\u0301te") == "\u00e9te"  # NFC composes


def test_wer_and_kept_mistake():
    assert b.wer("Je voudrais un café.", "je voudrais un café") == 0.0
    assert b.wer("je veux un café", "je voudrais un café") == pytest.approx(0.25)
    assert b.kept_mistake(0.1) is True
    assert b.kept_mistake(0.11) is False


def test_parse_clips(tmp_path):
    p = tmp_path / "c.csv"
    p.write_text(
        "file,locale,verbatim_reference,has_mistake\n"
        "# comment,x,y,z\n"
        'fr_01.m4a,fr-FR,"Je veux, un café",true\n'
        "en_01.m4a,en-US,I like it,false\n"
    )
    clips = b.parse_clips(p)
    assert [c.file for c in clips] == ["fr_01.m4a", "en_01.m4a"]
    assert clips[0].verbatim_reference == "Je veux, un café"
    assert clips[0].has_mistake is True and clips[1].has_mistake is False


def test_parse_clips_bad_header(tmp_path):
    p = tmp_path / "c.csv"
    p.write_text("file,locale,reference\nx,y,z\n")
    with pytest.raises(b.BakeoffError, match="header"):
        b.parse_clips(p)


def test_parse_clips_bad_flag(tmp_path):
    p = tmp_path / "c.csv"
    p.write_text("file,locale,verbatim_reference,has_mistake\nx,fr-FR,y,maybe\n")
    with pytest.raises(b.BakeoffError, match="has_mistake"):
        b.parse_clips(p)


def test_assign_ab_deterministic_and_key():
    items = [f"Q{i}" for i in range(10)]
    a = b.assign_ab(items, seed=3)
    assert a == b.assign_ab(items, seed=3)
    assert {x.label for x in a} == set(items)
    for x in a:
        assert {x.a_model, x.b_model} == {"haiku", "sonnet"}
    assert any(x.a_model == "haiku" for x in a) and any(x.a_model == "sonnet" for x in a)


def test_run_speech_with_fakes():
    clips = [
        b.Clip("a.wav", "fr-FR", "je veux un café", True),
        b.Clip("b.wav", "en-US", "i like it", False),
    ]
    t = FakeTranscriber(["Je veux un café.", "I like that"])
    rows = b.run_speech(clips, {"fake": t}, load_wav=lambda c: b"wav")
    assert rows[0].wer == 0.0 and rows[0].kept_mistake is True
    assert rows[1].kept_mistake is None
    assert rows[1].wer == pytest.approx(1 / 3)
    assert rows[0].latency_ms >= 0


def test_run_speech_records_error():
    class Boom:
        def transcribe(self, *a, **k):
            raise RuntimeError("down")

    rows = b.run_speech([b.Clip("a", "fr-FR", "x", False)], {"boom": Boom()}, lambda c: b"")
    assert rows[0].error == "down" and rows[0].wer is None


def test_render_speech_report():
    rows = [
        b.SpeechRow("fake", "a.wav", "fr-FR", "x", "x", 0.0, 120.0, True),
        b.SpeechRow("fake", "b.wav", "fr-FR", "y", "z", 1.0, 80.0, False),
        b.SpeechRow("fake", "c.wav", "en-US", "y", "y", 0.0, 100.0, None),
    ]
    md = b.render_speech_report(rows, {"synthesize": [10.0, 20.0, 30.0]}, "2026-12-04 10:00")
    assert "2026-12-04 10:00" in md
    assert "## fake" in md and "## Summary" in md
    assert "a.wav" in md
    assert "fr-FR" in md and "0.50" in md  # mean WER fr
    assert "50%" in md  # kept-mistake rate (1 of 2 mistake rows in fr)
    assert "synthesize" in md and "20" in md  # median


def test_run_llm_compare_and_render():
    haiku, sonnet = FakeLLM(cost=0.001), FakeLLM(cost=0.01)
    transcripts = [
        {
            "language": "fr",
            "scenario_title": "Banque",
            "scenario_goal": "Ouvrir un compte",
            "turns": [{"speaker": "learner", "kind": "practice", "text": "Je veux ouvrir"}],
        }
    ]
    res = b.run_llm_compare(["Q ?"], transcripts, {"haiku": haiku, "sonnet": sonnet}, seed=1)
    assert len(res.items) == 2
    assert res.cost["haiku"] == pytest.approx(0.002)
    assert res.cost["sonnet"] == pytest.approx(0.02)
    md = b.render_llm_report(res, "ts")
    assert "Option A" in md and "Option B" in md
    assert md.index("Answer key") > md.index("Option B")
    assert "Q1" in md and "T1" in md
    assert "A=haiku" in md or "A=sonnet" in md
    assert isinstance(res.items[0].outputs["haiku"], (HelpReply, Feedback))


def test_missing_credentials_message():
    class S:
        azure_speech_key = ""
        openai_api_key = None

    with pytest.raises(b.BakeoffError, match="AZURE_SPEECH_KEY"):
        b.check_credentials("speech", S(), ["azure"], env={})
    with pytest.raises(b.BakeoffError, match="OPENAI_API_KEY"):
        b.check_credentials("speech", S(), ["openai"], env={})
    with pytest.raises(b.BakeoffError, match="ANTHROPIC_API_KEY"):
        b.check_credentials("llm", S(), [], env={})
