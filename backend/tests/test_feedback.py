import logging
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from coach.ai.llm import LLMError, LLMRefusal
from coach.ai.schemas import Correction, Feedback
from coach.feedback import compute_scores
from coach.models import Mistake, PracticeSession, Turn
from coach.review import normalize
from tests.conftest import auth_headers
from tests.helpers import post_turn, start


def corr(corrected="Je voudrais un café.", turn_index=1, original="Je veux café", reason="شرح"):
    return Correction(
        turn_index=turn_index,
        original=original,
        corrected=corrected,
        reason=reason,
        category="grammar",
    )


def set_feedback(providers, corrections, new_words=("café",)):
    providers.llm.values["feedback"] = Feedback(
        corrections=list(corrections), new_words=list(new_words)
    )


def end(client, user, sid):
    return client.post(f"/sessions/{sid}/end", headers=auth_headers(user))


def mistakes(db, user):
    return list(db.scalars(select(Mistake).where(Mistake.user_id == user.id)))


def feedback_calls(providers):
    return [c for c in providers.llm.calls if c[0] == "feedback"]


def played(client, user, clip, n=1):
    sid = start(client, user)["session"]["id"]
    for _ in range(n):
        assert post_turn(client, user, sid, clip).status_code == 200
    return sid


def test_end_generates_feedback_and_saves_mistakes(client, user, clip, providers, db):
    sid = played(client, user, clip, 2)
    set_feedback(
        providers,
        [
            corr(corrected="Je voudrais un café."),
            corr(corrected="Je voudrais ouvrir un compte.", turn_index=2),
            corr(corrected="Bonjour madame.", turn_index=1),
        ],
        ["café", "compte"],
    )
    r = end(client, user, sid)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "feedback_ready"
    assert body["scores"] == {"fluency": None, "pronunciation": None, "new_words": 2}
    assert body["new_words"] == ["café", "compte"]
    assert [c["corrected"] for c in body["corrections"]] == [
        "Je voudrais un café.",
        "Je voudrais ouvrir un compte.",
        "Bonjour madame.",
    ]
    assert all("audio_key" not in c for c in body["corrections"])
    assert [c["audio_url"] for c in body["corrections"]] == [
        f"mem://sessions/{sid}/fix-{n}.mp3" for n in range(3)
    ]
    ms = mistakes(db, user)
    assert len(ms) == 3
    assert {m.source for m in ms} == {"auto"}
    assert {m.status for m in ms} == {"to_review"}
    assert {m.explanation for m in ms} == {"شرح"}
    assert {str(m.id) for m in ms} == {c["mistake_id"] for c in body["corrections"]}
    now = datetime.now(UTC)
    for m in ms:
        assert abs((m.due_at - now) - timedelta(days=1)) < timedelta(minutes=1)
        assert m.correct_streak == 0
        assert m.normalized == normalize(m.corrected)
        assert m.session_id == uuid.UUID(sid)
        assert m.audio_key in providers.storage.objects
    by_corrected = {m.corrected: m for m in ms}
    t1 = db.scalar(select(Turn).where(Turn.session_id == uuid.UUID(sid), Turn.idx == 1))
    assert by_corrected["Je voudrais un café."].turn_id == t1.id
    s = db.get(PracticeSession, uuid.UUID(sid))
    db.refresh(s)
    assert s.status == "feedback_ready" and s.ended_at and s.duration_s is not None
    assert s.duration_s == int((s.ended_at - s.started_at).total_seconds())
    assert s.feedback["corrections"][0]["mistake_id"] == body["corrections"][0]["mistake_id"]
    assert s.feedback["corrections"][0]["audio_key"] == f"sessions/{sid}/fix-0.mp3"
    assert client.get(f"/sessions/{sid}/feedback", headers=auth_headers(user)).json() == body


def test_end_without_learner_turns_skips_llm(client, user, providers, db):
    sid = start(client, user)["session"]["id"]
    r = end(client, user, sid)
    assert r.status_code == 200
    assert r.json() == {
        "status": "feedback_ready",
        "scores": {"fluency": None, "pronunciation": None, "new_words": 0},
        "corrections": [],
        "new_words": [],
    }
    assert feedback_calls(providers) == []
    assert mistakes(db, user) == []


def test_feedback_runs_after_cap(client, user, clip, providers, db):
    sid = played(client, user, clip)
    s = db.get(PracticeSession, uuid.UUID(sid))
    s.ai_cost_usd = 5
    db.commit()
    assert post_turn(client, user, sid, clip).status_code == 409
    set_feedback(providers, [corr()])
    r = end(client, user, sid)
    assert r.json()["status"] == "feedback_ready"
    assert len(r.json()["corrections"]) == 1
    db.refresh(s)
    assert float(s.ai_cost_usd) > 5  # feedback cost still added


def test_feedback_cost_is_llm_plus_tts(client, user, clip, providers, db):
    sid = played(client, user, clip)
    s = db.get(PracticeSession, uuid.UUID(sid))
    db.refresh(s)
    before = float(s.ai_cost_usd)
    providers.llm.cost = 0.01
    set_feedback(providers, [corr(corrected="x" * 1000)])
    end(client, user, sid)
    db.refresh(s)
    expected = 0.01 + 1000 / 1_000_000 * providers.settings.tts_usd_per_million_chars
    assert float(s.ai_cost_usd) - before == pytest.approx(expected, abs=1e-5)


@pytest.mark.parametrize(
    "failure",
    [LLMError("bad"), LLMRefusal("no"), httpx.ConnectError("down"), RuntimeError("boom")],
)
def test_feedback_failure_then_retry(client, user, clip, providers, db, failure, caplog):
    sid = played(client, user, clip)
    providers.llm.raise_on["feedback"] = failure
    with caplog.at_level(logging.WARNING):
        r = end(client, user, sid)
    assert r.status_code == 200
    assert r.json()["status"] == "feedback_failed"
    assert r.json()["corrections"] == []
    assert any(rec.levelno == logging.WARNING for rec in caplog.records)
    assert mistakes(db, user) == []
    s = db.get(PracticeSession, uuid.UUID(sid))
    db.refresh(s)
    assert s.status == "feedback_failed" and s.ended_at and s.duration_s is not None
    assert s.feedback is None

    del providers.llm.raise_on["feedback"]
    set_feedback(providers, [corr()])
    r = client.post(f"/sessions/{sid}/feedback", headers=auth_headers(user))
    assert r.status_code == 200 and r.json()["status"] == "feedback_ready"
    assert len(mistakes(db, user)) == 1
    r = client.post(f"/sessions/{sid}/feedback", headers=auth_headers(user))
    assert r.status_code == 409 and r.json()["error"] == "feedback_not_retryable"
    assert len(mistakes(db, user)) == 1


def test_tts_failure_saves_nothing(client, user, clip, providers, db):
    sid = played(client, user, clip)
    set_feedback(providers, [corr(corrected="Un."), corr(corrected="Deux.")])
    real = providers.synthesizer.synthesize

    def flaky(text, locale, slow=False):
        if text == "Deux.":
            raise httpx.ReadTimeout("tts")
        return real(text, locale, slow)

    providers.synthesizer.synthesize = flaky
    s = db.get(PracticeSession, uuid.UUID(sid))
    db.refresh(s)
    cost_before = float(s.ai_cost_usd)
    r = end(client, user, sid)
    assert r.json()["status"] == "feedback_failed"
    assert mistakes(db, user) == []
    assert not [k for k in providers.storage.objects if "fix-" in k]  # fix-0 was cleaned up
    db.refresh(s)
    assert s.feedback is None and s.scores is None
    assert float(s.ai_cost_usd) == pytest.approx(cost_before, abs=1e-5)


def test_retry_on_non_failed_session_is_rejected(client, user, clip, providers):
    sid = played(client, user, clip)
    r = client.post(f"/sessions/{sid}/feedback", headers=auth_headers(user))
    assert r.status_code == 409 and r.json()["error"] == "feedback_not_retryable"
    end(client, user, sid)
    r = client.post(f"/sessions/{sid}/feedback", headers=auth_headers(user))
    assert r.status_code == 409 and r.json()["error"] == "feedback_not_retryable"


def test_duplicate_correction_not_saved_twice(client, user, clip, providers, db):
    set_feedback(providers, [corr(corrected="Je voudrais un café.")])
    s1 = played(client, user, clip)
    first = end(client, user, s1).json()
    s2 = played(client, user, clip)
    set_feedback(providers, [corr(corrected="  je voudrais un CAFÉ ! ")])
    second = end(client, user, s2).json()
    assert len(mistakes(db, user)) == 1
    assert second["corrections"][0]["mistake_id"] == first["corrections"][0]["mistake_id"]
    assert second["corrections"][0]["audio_url"]


def test_duplicates_within_one_batch_make_one_mistake(client, user, clip, providers, db):
    sid = played(client, user, clip)
    set_feedback(
        providers,
        [
            corr(corrected="Bonjour.", reason="premier"),
            corr(corrected="bonjour", reason="second"),
            corr(corrected="Merci."),
        ],
    )
    body = end(client, user, sid).json()
    assert len(mistakes(db, user)) == 2
    assert [c["corrected"] for c in body["corrections"]] == ["Bonjour.", "Merci."]
    assert body["corrections"][0]["reason"] == "premier"
    ms = {m.corrected: m for m in mistakes(db, user)}
    assert ms["Bonjour."].explanation == "premier"


def test_mastered_duplicate_reopens(client, user, clip, providers, db):
    sid = played(client, user, clip)
    old = Mistake(
        user_id=user.id,
        language="fr",
        corrected="Je voudrais un café.",
        normalized=normalize("Je voudrais un café."),
        category="grammar",
        source="manual",
        status="mastered",
        correct_streak=4,
        due_at=None,
    )
    db.add(old)
    db.commit()
    set_feedback(providers, [corr()])
    body = end(client, user, sid).json()
    assert body["corrections"][0]["mistake_id"] == str(old.id)
    db.refresh(old)
    assert len(mistakes(db, user)) == 1
    assert old.status == "to_review" and old.correct_streak == 0
    assert abs((old.due_at - datetime.now(UTC)) - timedelta(days=1)) < timedelta(minutes=1)


def test_existing_to_review_reused_as_is(client, user, clip, providers, db):
    sid = played(client, user, clip)
    due = datetime.now(UTC) + timedelta(days=5)
    old = Mistake(
        user_id=user.id,
        language="fr",
        corrected="Je voudrais un café.",
        normalized=normalize("Je voudrais un café."),
        category="grammar",
        source="manual",
        status="to_review",
        correct_streak=2,
        due_at=due,
    )
    db.add(old)
    db.commit()
    set_feedback(providers, [corr()])
    end(client, user, sid)
    db.refresh(old)
    assert old.correct_streak == 2 and old.due_at == due and old.source == "manual"


def test_same_text_other_language_is_not_a_duplicate(client, user, clip, providers, db):
    db.add(
        Mistake(
            user_id=user.id,
            language="en",
            corrected="Je voudrais un café.",
            normalized=normalize("Je voudrais un café."),
            category="grammar",
            source="manual",
            status="to_review",
        )
    )
    db.commit()
    sid = played(client, user, clip)
    set_feedback(providers, [corr()])
    end(client, user, sid)
    assert len(mistakes(db, user)) == 2


def test_unknown_turn_index_keeps_mistake_without_turn(client, user, clip, providers, db):
    sid = played(client, user, clip)
    set_feedback(
        providers,
        [corr(corrected="Un.", turn_index=99), corr(corrected="Deux.", turn_index=0)],
    )  # 99 does not exist; 0 is the coach's opening line
    end(client, user, sid)
    ms = mistakes(db, user)
    assert len(ms) == 2 and all(m.turn_id is None for m in ms)


def test_empty_corrected_is_skipped(client, user, clip, providers, db):
    sid = played(client, user, clip)
    set_feedback(providers, [corr(corrected="   "), corr(corrected="Merci.")])
    body = end(client, user, sid).json()
    assert [c["corrected"] for c in body["corrections"]] == ["Merci."]
    assert len(mistakes(db, user)) == 1
    assert {k for k in providers.storage.objects if "fix-" in k} == {f"sessions/{sid}/fix-0.mp3"}


def test_scores_none_without_pronunciation(client, user, clip, providers):
    sid = played(client, user, clip, 2)
    set_feedback(providers, [], ["a", "b", "c"])
    assert end(client, user, sid).json()["scores"] == {
        "fluency": None,
        "pronunciation": None,
        "new_words": 3,
    }


def test_compute_scores_averages_learner_practice_turns():
    def t(speaker, kind, pron):
        return Turn(speaker=speaker, kind=kind, pronunciation=pron, text="x", idx=0)

    turns = [
        t("coach", "practice", {"accuracy": 100.0, "fluency": 100.0}),
        t("learner", "help", {"accuracy": 100.0, "fluency": 100.0}),
        t("learner", "practice", {"accuracy": 80.0, "fluency": 70.0}),
        t("learner", "practice", {"accuracy": 71.0, "fluency": 61.0}),
        t("learner", "practice", None),
    ]
    out = compute_scores(turns, Feedback(corrections=[], new_words=["a"]))
    assert out == {"fluency": 65.5, "pronunciation": 75.5, "new_words": 1}


def test_end_is_idempotent(client, user, clip, providers, db):
    sid = played(client, user, clip)
    set_feedback(providers, [corr()])
    first = end(client, user, sid)
    s = db.get(PracticeSession, uuid.UUID(sid))
    db.refresh(s)
    ended_at, cost = s.ended_at, s.ai_cost_usd
    second = end(client, user, sid)
    assert second.status_code == 200 and second.json() == first.json()
    assert len(feedback_calls(providers)) == 1
    db.refresh(s)
    assert s.ended_at == ended_at and s.ai_cost_usd == cost
    assert len(mistakes(db, user)) == 1


def test_end_on_failed_session_returns_failed_without_regenerating(client, user, clip, providers):
    sid = played(client, user, clip)
    providers.llm.raise_on["feedback"] = LLMError("x")
    end(client, user, sid)
    r = end(client, user, sid)
    assert r.json()["status"] == "feedback_failed"
    assert len(feedback_calls(providers)) == 1


@pytest.mark.parametrize("failing", [False, True])
def test_turns_rejected_after_end(client, user, clip, providers, failing):
    sid = played(client, user, clip)
    if failing:
        providers.llm.raise_on["feedback"] = LLMError("x")
    end(client, user, sid)
    r = post_turn(client, user, sid, clip)
    assert r.status_code == 409 and r.json()["error"] == "session_ended"
    for path in ("hint", "repeat"):
        r = client.post(f"/sessions/{sid}/{path}", headers=auth_headers(user))
        assert r.status_code == 409 and r.json()["error"] == "session_ended"


def test_turn_rejected_while_ended_but_feedback_pending(client, user, clip, providers, db):
    sid = played(client, user, clip)
    s = db.get(PracticeSession, uuid.UUID(sid))
    s.status = "ended"
    db.commit()
    r = post_turn(client, user, sid, clip)
    assert r.status_code == 409 and r.json()["error"] == "session_ended"


def test_get_feedback_while_active_is_409(client, user, providers):
    sid = start(client, user)["session"]["id"]
    r = client.get(f"/sessions/{sid}/feedback", headers=auth_headers(user))
    assert r.status_code == 409 and r.json()["error"] == "session_active"


def test_feedback_endpoints_are_owner_only(client, user, clip, providers, db):
    from coach.models import User

    sid = played(client, user, clip)
    other = User()
    db.add(other)
    db.commit()
    for method, path in (("post", "end"), ("get", "feedback"), ("post", "feedback")):
        r = getattr(client, method)(f"/sessions/{sid}/{path}", headers=auth_headers(other))
        assert r.status_code == 404


def test_corrections_and_new_words_capped_at_five(client, user, clip, providers, db):
    sid = played(client, user, clip)
    set_feedback(
        providers,
        [corr(corrected="Un."), corr(corrected="un")]  # duplicate must not use up a slot
        + [corr(corrected=f"Phrase {n}.") for n in range(2, 8)],
        [f"w{n}" for n in range(9)],
    )
    body = end(client, user, sid).json()
    assert len(body["corrections"]) == 5 and len(mistakes(db, user)) == 5
    assert [c["corrected"] for c in body["corrections"]][:2] == ["Un.", "Phrase 2."]
    fix_texts = {
        c["text"]
        for c in providers.synthesizer.calls
        if "Phrase" in c["text"] or c["text"] == "Un."
    }
    assert len(fix_texts) == 5  # exactly 5 TTS calls for corrections, none for the 6th and 7th
    assert len([k for k in providers.storage.objects if "fix-" in k]) == 5
    assert body["new_words"] == ["w0", "w1", "w2", "w3", "w4"]
    assert body["scores"]["new_words"] == 5
