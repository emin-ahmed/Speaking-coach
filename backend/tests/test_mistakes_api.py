import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from coach import notebook
from coach.ai.llm import LLMError
from coach.ai.schemas import PhraseGloss
from coach.models import Mistake, PracticeSession, Turn, User, utcnow
from coach.review import normalize
from coach.speech.types import Transcript
from tests.conftest import auth_headers

PHRASE = "Je voudrais ouvrir un compte."


def add_mistake(db, user, corrected=PHRASE, **kw) -> Mistake:
    values = {
        "user_id": user.id,
        "language": "fr",
        "corrected": corrected,
        "normalized": normalize(corrected),
        "category": "grammar",
        "source": "auto",
        "status": "to_review",
        "correct_streak": 0,
        "due_at": utcnow() - timedelta(hours=1),
    }
    values.update(kw)
    m = Mistake(**values)
    db.add(m)
    db.commit()
    return m


def make_turn(db, user, language="fr") -> Turn:
    s = PracticeSession(user_id=user.id, scenario_id="fr_bank", language=language)
    db.add(s)
    db.flush()
    t = Turn(session_id=s.id, idx=0, speaker="learner", kind="practice", text="x")
    db.add(t)
    db.commit()
    return t


def other_user(db) -> User:
    u = User(id=uuid.uuid4(), recording_consent_at=utcnow())
    db.add(u)
    db.commit()
    return u


def ids(r) -> list[str]:
    return [i["id"] for i in r.json()["items"]]


# ---------- listing ----------


def test_list_filters_and_order(client, user, db):
    old = add_mistake(db, user, "Un.", created_at=utcnow() - timedelta(days=2))
    done = add_mistake(db, user, "Deux.", status="mastered", due_at=None)
    future = add_mistake(db, user, "Trois.", due_at=utcnow() + timedelta(days=5))
    en = add_mistake(db, user, "Four.", language="en")
    add_mistake(db, other_user(db), "Autre.")
    h = auth_headers(user)
    assert ids(client.get("/mistakes", headers=h)) == [str(x.id) for x in (en, future, done, old)]
    r = client.get("/mistakes?filter=to_review", headers=h)
    assert set(ids(r)) == {str(old.id), str(future.id), str(en.id)}  # not-yet-due included
    assert ids(client.get("/mistakes?filter=mastered", headers=h)) == [str(done.id)]
    assert set(ids(client.get("/mistakes?language=fr", headers=h))) == {
        str(old.id),
        str(done.id),
        str(future.id),
    }
    assert client.get("/mistakes?filter=nope", headers=h).status_code == 422


def test_mistake_out_shape(client, user, db):
    m = add_mistake(db, user, explanation="شرح", audio_key="mistakes/x.mp3")
    bare = add_mistake(db, user, "Sans audio.")
    items = {
        i["id"]: i for i in client.get("/mistakes", headers=auth_headers(user)).json()["items"]
    }
    one = items[str(m.id)]
    assert set(one) == {
        "id", "original", "corrected", "explanation", "category", "source", "status",
        "due_at", "audio_url", "session_id",
    }  # fmt: skip
    assert one["audio_url"] == "mem://mistakes/x.mp3"
    assert items[str(bare.id)]["audio_url"] is None


def test_due_list_summary_and_exclusions(client, user, db):
    now = utcnow()
    second = add_mistake(db, user, "B.", due_at=now - timedelta(hours=1))
    first = add_mistake(db, user, "A.", due_at=now - timedelta(days=2))
    add_mistake(db, user, "Later.", due_at=now + timedelta(days=1))
    add_mistake(db, user, "Done.", status="mastered", due_at=None)
    add_mistake(db, user, "English.", language="en", due_at=now - timedelta(days=1))
    add_mistake(db, other_user(db), "Autre.", due_at=now - timedelta(days=1))
    h = auth_headers(user)
    r = client.get("/reviews/due?language=fr", headers=h)
    assert ids(r) == [str(first.id), str(second.id)]
    assert len(client.get("/reviews/due", headers=h).json()["items"]) == 3
    assert client.get("/reviews/summary?language=fr", headers=h).json() == {
        "due_count": 2,
        "minutes": 1,
    }
    assert client.get("/reviews/summary", headers=h).json() == {"due_count": 3, "minutes": 1}


def test_due_list_capped_at_twenty(client, user, db):
    for i in range(22):
        add_mistake(db, user, f"Phrase {i}.")
    assert len(client.get("/reviews/due", headers=auth_headers(user)).json()["items"]) == 20
    assert client.get("/reviews/summary", headers=auth_headers(user)).json()["due_count"] == 22


# ---------- manual save ----------


def save(client, user, turn, text=PHRASE):
    return client.post(
        "/mistakes", json={"turn_id": str(turn.id), "text": text}, headers=auth_headers(user)
    )


def test_manual_save_creates_entry(client, user, db, providers):
    turn = make_turn(db, user)
    s = db.get(PracticeSession, turn.session_id)
    before = float(s.ai_cost_usd)
    r = save(client, user, turn, f"  {PHRASE}  ")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["corrected"] == PHRASE and body["original"] is None
    assert body["explanation"] == "مرحبا" and body["category"] == "other"
    assert body["source"] == "manual" and body["status"] == "to_review"
    assert body["session_id"] == str(s.id)
    key = f"mistakes/{body['id']}.mp3"
    assert key in providers.storage.objects and body["audio_url"] == f"mem://{key}"
    assert providers.synthesizer.calls[-1]["locale"] == "fr-FR"
    assert providers.llm.calls[-1] == ("gloss", PHRASE, "fr")
    due = datetime.fromisoformat(body["due_at"])
    assert abs(due - (datetime.now(UTC) + timedelta(days=1))) < timedelta(minutes=1)
    db.refresh(s)
    assert float(s.ai_cost_usd) > before


def test_manual_save_existing_returns_200_without_calls(client, user, db, providers):
    turn = make_turn(db, user)
    assert save(client, user, turn).status_code == 201
    calls, tts = len(providers.llm.calls), len(providers.synthesizer.calls)
    r = save(client, user, turn, "je voudrais ouvrir un compte")
    assert r.status_code == 200
    assert (len(providers.llm.calls), len(providers.synthesizer.calls)) == (calls, tts)
    assert len(db.scalars(select(Mistake)).all()) == 1


def test_manual_save_reopens_mastered(client, user, db, providers):
    turn = make_turn(db, user)
    old = add_mistake(db, user, status="mastered", due_at=None, correct_streak=3)
    r = save(client, user, turn)
    assert r.status_code == 200 and r.json()["id"] == str(old.id)
    db.refresh(old)
    assert old.status == "to_review" and old.correct_streak == 0 and old.due_at is not None
    assert providers.llm.calls == []


def test_manual_save_other_users_turn_404(client, user, db):
    turn = make_turn(db, other_user(db))
    r = save(client, user, turn)
    assert r.status_code == 404 and r.json() == {"error": "not_found"}
    assert client.post(
        "/mistakes", json={"turn_id": str(uuid.uuid4()), "text": "x"}, headers=auth_headers(user)
    ).status_code == 404  # fmt: skip


@pytest.mark.parametrize("text", ["", "   ", "x" * 301])
def test_manual_save_bad_text_422(client, user, db, text):
    r = save(client, user, make_turn(db, user), text)
    assert r.status_code == 422 and r.json() == {"error": "bad_request"}


def test_manual_save_300_chars_ok(client, user, db):
    assert save(client, user, make_turn(db, user), "x" * 300).status_code == 201


def test_manual_save_llm_failure_saves_nothing(client, user, db, providers):
    providers.llm.raise_on["gloss"] = LLMError("boom")
    r = save(client, user, make_turn(db, user))
    assert r.status_code == 503
    assert db.scalars(select(Mistake)).all() == [] and providers.storage.objects == {}


def test_manual_save_tts_failure_saves_nothing(client, user, db, providers):
    def boom(*a, **k):
        raise LLMError("tts")

    providers.synthesizer.synthesize = boom
    assert save(client, user, make_turn(db, user)).status_code == 503
    assert db.scalars(select(Mistake)).all() == []


def test_manual_save_uses_session_language(client, user, db, providers):
    turn = make_turn(db, user, language="en")
    r = save(client, user, turn, "I would like a coffee")
    assert r.status_code == 201
    assert providers.synthesizer.calls[-1]["locale"] == "en-US"
    assert providers.llm.calls[-1] == ("gloss", "I would like a coffee", "en")


# ---------- race-safe upsert ----------


def test_upsert_race_reuses_existing_row(db, user, monkeypatch):
    existing = add_mistake(db, user, status="mastered", due_at=None, correct_streak=3)
    real = notebook.find_mistake
    calls = []

    def blind_first(*a, **k):
        calls.append(1)
        return None if len(calls) == 1 else real(*a, **k)

    monkeypatch.setattr(notebook, "find_mistake", blind_first)
    m, created = notebook.upsert_mistake(
        db, user.id, "fr", PHRASE, category="other", source="manual"
    )
    assert created is False and m.id == existing.id
    assert m.status == "to_review" and m.correct_streak == 0  # reopened
    assert len(db.scalars(select(Mistake)).all()) == 1
    db.commit()  # the outer transaction survived the savepoint rollback


def test_unique_index_rejects_duplicates(db, user):
    add_mistake(db, user)
    with pytest.raises(IntegrityError):
        add_mistake(db, user, "JE VOUDRAIS ouvrir un compte")
    db.rollback()


# ---------- review attempt ----------


def review(client, user, mistake, audio):
    return client.post(
        f"/mistakes/{mistake.id}/review",
        files={"audio": ("clip.m4a", audio, "audio/mp4")},
        headers=auth_headers(user),
    )


def say(providers, *texts):
    providers.transcriber.texts[:] = list(texts)


def test_review_correct_advances(client, user, db, providers, clip):
    m = add_mistake(db, user)
    say(providers, "je voudrais ouvrir une compte")
    r = review(client, user, m, clip)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["said"] == "je voudrais ouvrir une compte" and body["correct"] is True
    assert body["status"] == "to_review" and body["pronunciation"] is None
    assert abs(datetime.fromisoformat(body["due_at"]) - (datetime.now(UTC) + timedelta(days=3))) < (
        timedelta(minutes=1)
    )
    call = providers.transcriber.calls[-1]
    assert call["locale"] == "fr-FR" and call["reference_text"] == PHRASE
    db.refresh(m)
    assert m.correct_streak == 1 and m.last_reviewed_at is not None
    assert m.last_reviewed_at.tzinfo is not None


def test_review_early_is_allowed_and_schedules_from_now(client, user, db, providers, clip):
    m = add_mistake(db, user, due_at=utcnow() + timedelta(days=5))
    say(providers, PHRASE)
    assert review(client, user, m, clip).json()["correct"] is True
    db.refresh(m)
    assert abs(m.due_at - (utcnow() + timedelta(days=3))) < timedelta(minutes=1)


def test_review_incorrect_resets(client, user, db, providers, clip):
    m = add_mistake(db, user, correct_streak=2)
    say(providers, "bonjour madame")
    body = review(client, user, m, clip).json()
    assert body["correct"] is False and body["status"] == "to_review"
    db.refresh(m)
    assert m.correct_streak == 0
    assert abs(m.due_at - (utcnow() + timedelta(days=1))) < timedelta(minutes=1)


def test_review_third_correct_masters(client, user, db, providers, clip):
    m = add_mistake(db, user, correct_streak=2)
    say(providers, PHRASE)
    body = review(client, user, m, clip).json()
    assert body["status"] == "mastered" and body["due_at"] is None


def test_review_returns_pronunciation(client, user, db, providers, clip):
    from coach.speech.types import PronunciationScores

    m = add_mistake(db, user)
    t = providers.transcriber

    def with_scores(wav, locale, reference_text=None):
        t.calls.append({"locale": locale, "reference_text": reference_text})
        return Transcript(
            text=PHRASE,
            audio_seconds=1.0,
            pronunciation=PronunciationScores(accuracy=80, fluency=70),
        )

    t.transcribe = with_scores
    assert review(client, user, m, clip).json()["pronunciation"] == {"accuracy": 80, "fluency": 70}


def test_review_no_speech_changes_nothing(client, user, db, providers, clip):
    m = add_mistake(db, user, correct_streak=1)
    due = m.due_at
    say(providers, "   ")
    r = review(client, user, m, clip)
    assert r.status_code == 422 and r.json() == {"error": "no_speech"}
    db.refresh(m)
    assert m.correct_streak == 1 and m.due_at == due and m.last_reviewed_at is None


def test_review_mastered_is_409(client, user, db, providers, clip):
    m = add_mistake(db, user, status="mastered", due_at=None, correct_streak=3)
    r = review(client, user, m, clip)
    assert r.status_code == 409 and r.json() == {"error": "already_mastered"}
    assert providers.transcriber.calls == []


def test_review_long_clip_413(client, user, db, providers, long_clip):
    m = add_mistake(db, user)
    r = review(client, user, m, long_clip)
    assert r.status_code == 413 and r.json() == {"error": "audio_too_long"}
    assert providers.transcriber.calls == []


def test_review_oversize_413(client, user, db, providers):
    m = add_mistake(db, user)
    assert review(client, user, m, b"0" * 1_000_001).status_code == 413


def test_review_undecodable_422(client, user, db, providers):
    m = add_mistake(db, user)
    r = review(client, user, m, b"not audio")
    assert r.status_code == 422 and r.json() == {"error": "no_speech"}


def test_review_other_users_mistake_404(client, user, db, clip):
    m = add_mistake(db, other_user(db))
    assert review(client, user, m, clip).status_code == 404


def test_review_unknown_id_404(client, user, clip):
    r = client.post(
        f"/mistakes/{uuid.uuid4()}/review",
        files={"audio": ("c.m4a", clip, "audio/mp4")},
        headers=auth_headers(user),
    )
    assert r.status_code == 404


def test_review_logs_stt_cost(client, user, db, providers, clip, caplog):
    import logging

    m = add_mistake(db, user)
    say(providers, PHRASE)
    with caplog.at_level(logging.INFO, logger="coach.notebook"):
        review(client, user, m, clip)
    assert any("stt_cost" in r.message for r in caplog.records)


def test_gloss_value_type_is_used(client, user, db, providers):
    providers.llm.values["gloss"] = PhraseGloss(gloss="شرح خاص")
    r = save(client, user, make_turn(db, user))
    assert r.json()["explanation"] == "شرح خاص"
