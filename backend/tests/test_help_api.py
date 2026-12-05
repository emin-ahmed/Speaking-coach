import uuid

import pytest

from coach.ai.llm import LLMError
from coach.models import PracticeSession
from tests.conftest import auth_headers
from tests.helpers import assert_nothing_stored, count_turns, post_turn, start


def post_help(client, user, sid, *, text=None, audio=None, client_turn_id=None):
    data = {"client_turn_id": str(client_turn_id or uuid.uuid4())}
    files = None
    if text is not None:
        data["text"] = text
    if audio is not None:
        files = {"audio": ("q.m4a", audio, "audio/mp4")}
    return client.post(f"/sessions/{sid}/help", data=data, files=files, headers=auth_headers(user))


def test_help_text_question(client, user, providers):
    sid = start(client, user)["session"]["id"]
    r = post_help(client, user, sid, text="  Comment dire bonjour ?  ")
    assert r.status_code == 200, r.text
    body = r.json()
    q, a = body["question"], body["answer"]
    assert q["speaker"] == "learner" and q["kind"] == "help"
    assert q["text"] == "Comment dire bonjour ?" and q["idx"] == 1
    assert a["speaker"] == "coach" and a["kind"] == "help" and a["idx"] == 2
    assert a["text"] == "شرح"
    assert a["phrase_to_try"] == "Bonjour" and a["invite"] == "Dites : Bonjour"
    assert providers.llm.calls[0][0] == "help_reply"
    assert providers.llm.calls[0][2] == "Comment dire bonjour ?"
    assert providers.storage.objects[f"sessions/{sid}/2-coach.mp3"] == (
        b"mp3:Dites : Bonjour",
        "audio/mpeg",
    )
    assert providers.synthesizer.calls[-1]["locale"] == "fr-FR"
    assert f"sessions/{sid}/1-learner.m4a" not in providers.storage.objects


def test_help_audio_uses_help_locale(client, user, clip, providers):
    sid = start(client, user)["session"]["id"]
    providers.transcriber.texts = ["كيف نقول مرحبا ؟"]
    r = post_help(client, user, sid, audio=clip)
    assert r.status_code == 200, r.text
    assert providers.transcriber.calls[0]["locale"] == "ar-SA"
    assert r.json()["question"]["text"] == "كيف نقول مرحبا ؟"
    assert f"sessions/{sid}/1-learner.m4a" in providers.storage.objects


def test_help_audio_rejections(client, user, clip, long_clip, providers, db):
    sid = start(client, user)["session"]["id"]
    providers.transcriber.texts = [""]
    r = post_help(client, user, sid, audio=clip)
    assert r.status_code == 422 and r.json() == {"error": "no_speech"}
    r = post_help(client, user, sid, audio=long_clip)
    assert r.status_code == 413 and r.json()["error"] == "audio_too_long"
    assert providers.llm.calls == []
    assert_nothing_stored(db, providers, sid)


def test_help_requires_exactly_one_input(client, user, clip, providers):
    sid = start(client, user)["session"]["id"]
    for kwargs in ({}, {"text": "a", "audio": clip}):
        r = post_help(client, user, sid, **kwargs)
        assert r.status_code == 422 and r.json() == {"error": "bad_request"}
    assert providers.llm.calls == []


@pytest.mark.parametrize("text", ["", "   \n ", "x" * 501])
def test_help_bad_text(client, user, providers, db, text):
    sid = start(client, user)["session"]["id"]
    r = post_help(client, user, sid, text=text)
    assert r.status_code == 422 and r.json() == {"error": "bad_request"}
    assert providers.llm.calls == []
    assert_nothing_stored(db, providers, sid)


def test_help_text_500_chars_ok_and_arabic_passthrough(client, user, providers):
    sid = start(client, user)["session"]["id"]
    assert post_help(client, user, sid, text="x" * 500).status_code == 200
    r = post_help(client, user, sid, text="شنو معناها hello")
    assert r.json()["question"]["text"] == "شنو معناها hello"


def test_help_then_turn_context_contains_help(client, user, clip, providers):
    sid = start(client, user)["session"]["id"]
    post_help(client, user, sid, text="Aide ?")
    assert post_turn(client, user, sid, clip).status_code == 200
    ctx = providers.llm.calls[-1][1]
    assert providers.llm.calls[-1][0] == "coach_reply"
    helps = [t for t in ctx.turns if t.kind == "help"]
    assert [(t.speaker, t.text) for t in helps] == [("learner", "Aide ?"), ("coach", "شرح")]


def test_help_retry_is_idempotent(client, user, providers, db):
    sid = start(client, user)["session"]["id"]
    cid = uuid.uuid4()
    first = post_help(client, user, sid, text="Aide ?", client_turn_id=cid).json()
    second = post_help(client, user, sid, text="Aide ?", client_turn_id=cid).json()
    assert first == second
    assert len(providers.llm.calls) == 1
    assert count_turns(db, sid) == 3


def test_failed_help_stores_nothing_and_costs_nothing(client, user, clip, providers, db):
    started = start(client, user)["session"]
    sid, cost = started["id"], started["ai_cost_usd"]
    providers.llm.raise_on["help_reply"] = LLMError("boom")
    providers.transcriber.texts = ["سؤال"]
    r = post_help(client, user, sid, audio=clip)
    assert r.status_code == 503
    assert_nothing_stored(db, providers, sid, cost_before=cost)


def test_help_cost_is_llm_plus_tts(client, user, providers, db, settings):
    sid = start(client, user)["session"]["id"]
    db.expire_all()
    before = float(db.get(PracticeSession, uuid.UUID(sid)).ai_cost_usd)
    post_help(client, user, sid, text="Aide ?")
    db.expire_all()
    after = float(db.get(PracticeSession, uuid.UUID(sid)).ai_cost_usd)
    expected = 0.001 + len("Dites : Bonjour") / 1_000_000 * settings.tts_usd_per_million_chars
    assert after - before == pytest.approx(expected, abs=2e-5)


def test_help_on_ended_session_is_409(client, user, providers, db):
    sid = start(client, user)["session"]["id"]
    db.get(PracticeSession, uuid.UUID(sid)).status = "ended"
    db.commit()
    r = post_help(client, user, sid, text="Aide ?")
    assert r.status_code == 409 and r.json() == {"error": "session_ended"}
    assert providers.llm.calls == []


def test_help_does_not_count_toward_turn_cap_but_cost_cap_applies(
    client, user, providers, db, settings
):
    sid = start(client, user)["session"]["id"]
    session = db.get(PracticeSession, uuid.UUID(sid))
    session.ai_cost_usd = settings.session_cost_cap_usd
    db.commit()
    r = post_help(client, user, sid, text="Aide ?")
    assert r.status_code == 409 and r.json() == {"error": "session_limit", "reason": "cost"}
    assert providers.llm.calls == []


def test_hint(client, user, providers, db):
    sid = start(client, user)["session"]["id"]
    db.expire_all()
    before = float(db.get(PracticeSession, uuid.UUID(sid)).ai_cost_usd)
    r = client.post(f"/sessions/{sid}/hint", headers=auth_headers(user))
    assert r.status_code == 200 and r.json() == {"hint": "Je voudrais", "gloss": "أريد"}
    assert count_turns(db, sid) == 1
    db.expire_all()
    assert float(db.get(PracticeSession, uuid.UUID(sid)).ai_cost_usd) == pytest.approx(
        before + 0.001, abs=2e-5
    )


def test_hint_blocked_by_cost_cap_and_ended(client, user, providers, db, settings):
    sid = start(client, user)["session"]["id"]
    session = db.get(PracticeSession, uuid.UUID(sid))
    session.ai_cost_usd = settings.session_cost_cap_usd
    db.commit()
    r = client.post(f"/sessions/{sid}/hint", headers=auth_headers(user))
    assert r.status_code == 409 and r.json() == {"error": "session_limit", "reason": "cost"}
    assert providers.llm.calls == []
    session.status = "ended"
    db.commit()
    r = client.post(f"/sessions/{sid}/hint", headers=auth_headers(user))
    assert r.status_code == 409 and r.json()["error"] == "session_ended"


def test_repeat_cached(client, user, providers, db):
    sid = start(client, user)["session"]["id"]
    n = len(providers.synthesizer.calls)
    r1 = client.post(f"/sessions/{sid}/repeat", headers=auth_headers(user))
    assert r1.status_code == 200
    assert r1.json() == {"audio_url": f"mem://sessions/{sid}/0-coach-slow.mp3"}
    assert providers.synthesizer.calls[-1]["slow"] is True
    assert f"sessions/{sid}/0-coach-slow.mp3" in providers.storage.objects
    r2 = client.post(f"/sessions/{sid}/repeat", headers=auth_headers(user))
    assert r2.json() == r1.json()
    assert len(providers.synthesizer.calls) == n + 1


def test_repeat_targets_last_practice_coach_turn(client, user, clip, providers):
    sid = start(client, user)["session"]["id"]
    post_turn(client, user, sid, clip)  # coach practice turn idx 2
    post_help(client, user, sid, text="Aide ?")  # help answer idx 4
    r = client.post(f"/sessions/{sid}/repeat", headers=auth_headers(user))
    assert r.json() == {"audio_url": f"mem://sessions/{sid}/2-coach-slow.mp3"}
    assert providers.synthesizer.calls[-1]["text"] == "Avez-vous une pièce d'identité ?"


def test_repeat_nothing_to_repeat(client, user, providers, db):
    sid = start(client, user)["session"]["id"]
    from sqlalchemy import delete

    from coach.models import Turn

    db.execute(delete(Turn).where(Turn.session_id == uuid.UUID(sid)))
    db.commit()
    r = client.post(f"/sessions/{sid}/repeat", headers=auth_headers(user))
    assert r.status_code == 404 and r.json() == {"error": "nothing_to_repeat"}


def test_repeat_on_ended_session_and_other_user(client, user, providers, db):
    from coach.models import User, utcnow

    sid = start(client, user)["session"]["id"]
    other = User(id=uuid.uuid4(), recording_consent_at=utcnow())
    db.add(other)
    db.commit()
    for path in ("help", "hint", "repeat"):
        r = client.post(
            f"/sessions/{sid}/{path}",
            data={"client_turn_id": str(uuid.uuid4()), "text": "a"},
            headers=auth_headers(other),
        )
        assert r.status_code == 404
    db.get(PracticeSession, uuid.UUID(sid)).status = "ended"
    db.commit()
    r = client.post(f"/sessions/{sid}/repeat", headers=auth_headers(user))
    assert r.status_code == 409 and r.json()["error"] == "session_ended"


def test_repeat_cache_miss_blocked_at_cost_cap(client, user, providers, db, settings):
    sid = start(client, user)["session"]["id"]
    db.get(PracticeSession, uuid.UUID(sid)).ai_cost_usd = settings.session_cost_cap_usd
    db.commit()
    n = len(providers.synthesizer.calls)
    r = client.post(f"/sessions/{sid}/repeat", headers=auth_headers(user))
    assert r.status_code == 409 and r.json() == {"error": "session_limit", "reason": "cost"}
    assert len(providers.synthesizer.calls) == n
    assert f"sessions/{sid}/0-coach-slow.mp3" not in providers.storage.objects


def test_repeat_cached_allowed_at_cost_cap(client, user, providers, db, settings):
    sid = start(client, user)["session"]["id"]
    r1 = client.post(f"/sessions/{sid}/repeat", headers=auth_headers(user))
    assert r1.status_code == 200
    db.get(PracticeSession, uuid.UUID(sid)).ai_cost_usd = settings.session_cost_cap_usd
    db.commit()
    n = len(providers.synthesizer.calls)
    r2 = client.post(f"/sessions/{sid}/repeat", headers=auth_headers(user))
    assert r2.status_code == 200 and r2.json() == r1.json()
    assert len(providers.synthesizer.calls) == n


def test_help_no_speech_counts_stt_cost(client, user, clip, providers, db, settings):
    started = start(client, user)["session"]
    sid, cost = started["id"], started["ai_cost_usd"]
    providers.transcriber.texts = [""]
    r = post_help(client, user, sid, audio=clip)
    assert r.status_code == 422 and r.json() == {"error": "no_speech"}
    db.expire_all()
    spent = float(db.get(PracticeSession, uuid.UUID(sid)).ai_cost_usd) - cost
    assert spent == pytest.approx(settings.stt_usd_per_minute / 60, abs=1e-5)
