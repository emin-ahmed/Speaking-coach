import uuid
from datetime import UTC, datetime, timedelta

import pytest
from botocore.exceptions import ClientError
from sqlalchemy import func, select

from coach.jobs.purge_audio import purge_audio
from coach.models import Mistake, PracticeSession, Turn, User, utcnow
from tests.conftest import auth_headers
from tests.fakes import MemoryStorage

NOW = datetime(2026, 12, 1, tzinfo=UTC)


def make_user(db) -> User:
    u = User(id=uuid.uuid4(), recording_consent_at=utcnow())
    db.add(u)
    db.commit()
    return u


def make_session(db, user) -> PracticeSession:
    s = PracticeSession(user_id=user.id, scenario_id="fr_bank", language="fr")
    db.add(s)
    db.commit()
    return s


def add_turn(db, storage, session, idx, speaker, created_at=None, slow=False) -> Turn:
    ext = "m4a" if speaker == "learner" else "mp3"
    key = f"sessions/{session.id}/{idx}-{speaker}.{ext}"
    storage.put(key, b"audio", "audio/x")
    extra = {}
    if slow:
        extra["slow_audio_key"] = f"sessions/{session.id}/{idx}-coach-slow.mp3"
        storage.put(extra["slow_audio_key"], b"slow", "audio/mpeg")
    t = Turn(
        session_id=session.id,
        idx=idx,
        speaker=speaker,
        text=f"text {idx}",
        audio_key=key,
        extra=extra,
        created_at=created_at or NOW,
    )
    db.add(t)
    db.commit()
    return t


def add_mistake(db, storage, user, session, key, text="x") -> Mistake:
    storage.put(key, b"fix", "audio/mpeg")
    m = Mistake(
        user_id=user.id,
        session_id=session.id,
        language="fr",
        corrected=text,
        normalized=text,
        category="grammar",
        source="auto",
        audio_key=key,
    )
    db.add(m)
    db.commit()
    return m


def populate(db, storage, user):
    s = make_session(db, user)
    add_turn(db, storage, s, 0, "coach", slow=True)
    add_turn(db, storage, s, 1, "learner")
    m1 = add_mistake(db, storage, user, s, f"sessions/{s.id}/fix-0.mp3", "a")
    m2 = Mistake(
        user_id=user.id,
        language="fr",
        corrected="b",
        normalized="b",
        category="grammar",
        source="manual",
    )
    db.add(m2)
    db.flush()
    m2.audio_key = f"mistakes/{m2.id}.mp3"
    storage.put(m2.audio_key, b"fix", "audio/mpeg")
    db.commit()
    return s, m1, m2


# --- MemoryStorage.delete_prefix


def test_memory_delete_prefix():
    st = MemoryStorage()
    for k in ["a/1", "a/2", "ab/1", "b/1"]:
        st.put(k, b"x", "t")
    assert st.delete_prefix("a/") == 2
    assert set(st.objects) == {"ab/1", "b/1"}
    assert st.delete_prefix("a/") == 0


# --- DELETE /me/recordings


def test_delete_recordings_keeps_text(client, db, providers, user):
    s, _m1, _ = populate(db, providers.storage, user)
    r = client.delete("/me/recordings", headers=auth_headers(user))
    assert r.status_code == 200
    assert r.json() == {"deleted": 1}
    db.expire_all()
    turns = {t.idx: t for t in db.scalars(select(Turn).where(Turn.session_id == s.id))}
    assert turns[1].audio_key is None
    assert turns[1].text == "text 1"
    assert f"sessions/{s.id}/1-learner.m4a" not in providers.storage.objects


def test_delete_recordings_leaves_coach_audio(client, db, providers, user):
    s, _, _ = populate(db, providers.storage, user)
    client.delete("/me/recordings", headers=auth_headers(user))
    db.expire_all()
    coach = db.scalar(select(Turn).where(Turn.session_id == s.id, Turn.speaker == "coach"))
    assert coach.audio_key == f"sessions/{s.id}/0-coach.mp3"
    assert coach.audio_key in providers.storage.objects


def test_delete_recordings_ignores_other_users(client, db, providers, user):
    other = make_user(db)
    os_ = make_session(db, other)
    add_turn(db, providers.storage, os_, 1, "learner")
    populate(db, providers.storage, user)
    r = client.delete("/me/recordings", headers=auth_headers(user))
    assert r.json() == {"deleted": 1}
    assert f"sessions/{os_.id}/1-learner.m4a" in providers.storage.objects


def test_delete_recordings_storage_failure_changes_nothing(client, db, providers, user):
    s, _, _ = populate(db, providers.storage, user)

    def boom(keys):
        raise ClientError({"Error": {"Code": "500"}}, "DeleteObject")

    providers.storage.delete = boom
    r = client.delete("/me/recordings", headers=auth_headers(user))
    assert r.status_code == 503
    assert r.json() == {"error": "provider_unavailable"}
    db.expire_all()
    learner = db.scalar(select(Turn).where(Turn.session_id == s.id, Turn.speaker == "learner"))
    assert learner.audio_key is not None


# --- DELETE /me


def test_delete_account_removes_everything(client, db, providers, user):
    s, _m1, m2 = populate(db, providers.storage, user)
    other = make_user(db)
    os_, _om1, om2 = populate(db, providers.storage, other)
    s_id, m2_id, uid = s.id, m2.id, user.id
    before_other = {k for k in providers.storage.objects if str(os_.id) in k or str(om2.id) in k}

    r = client.delete("/me", headers=auth_headers(user))
    assert r.status_code == 204
    assert client.get("/me", headers=auth_headers(user)).status_code == 401

    db.expire_all()
    assert db.get(User, uid) is None
    for model, col in [(PracticeSession, "user_id"), (Mistake, "user_id")]:
        n = db.scalar(select(func.count()).select_from(model).where(getattr(model, col) == uid))
        assert n == 0
    assert db.scalar(select(func.count()).select_from(Turn).where(Turn.session_id == s_id)) == 0
    assert not [k for k in providers.storage.objects if str(s_id) in k or str(m2_id) in k]

    # the other user is untouched
    assert db.get(User, other.id) is not None
    assert db.scalar(select(func.count()).select_from(Turn).where(Turn.session_id == os_.id)) == 2
    assert (
        db.scalar(select(func.count()).select_from(Mistake).where(Mistake.user_id == other.id)) == 2
    )
    assert before_other <= set(providers.storage.objects)
    assert len(before_other) == 5


def test_delete_account_storage_failure_changes_nothing(client, db, providers, user):
    s, _, _ = populate(db, providers.storage, user)

    def boom(prefix):
        raise ClientError({"Error": {"Code": "500"}}, "ListObjectsV2")

    providers.storage.delete_prefix = boom
    r = client.delete("/me", headers=auth_headers(user))
    assert r.status_code == 503
    db.expire_all()
    assert db.get(User, user.id) is not None
    assert db.scalar(select(func.count()).select_from(Turn).where(Turn.session_id == s.id)) == 2
    assert client.get("/me", headers=auth_headers(user)).status_code == 200


# --- purge_audio


def test_purge_only_old_audio(db, user):
    st = MemoryStorage()
    s = make_session(db, user)
    old = add_turn(db, st, s, 0, "coach", NOW - timedelta(days=31))
    old_l = add_turn(db, st, s, 1, "learner", NOW - timedelta(days=31))
    new = add_turn(db, st, s, 2, "learner", NOW - timedelta(days=29))
    old_key, new_key = old.audio_key, new.audio_key

    assert purge_audio(db, st, NOW) == 2
    db.expire_all()
    assert db.get(Turn, old.id).audio_key is None
    assert db.get(Turn, old_l.id).audio_key is None
    assert db.get(Turn, old.id).text == "text 0"
    assert db.get(Turn, new.id).audio_key == new_key
    assert old_key not in st.objects
    assert new_key in st.objects
    assert purge_audio(db, st, NOW) == 0


def test_purge_removes_slow_repeat_object(db, user):
    st = MemoryStorage()
    s = make_session(db, user)
    t = add_turn(db, st, s, 0, "coach", NOW - timedelta(days=40), slow=True)
    assert purge_audio(db, st, NOW) == 1
    db.expire_all()
    assert st.objects == {}
    assert "slow_audio_key" not in db.get(Turn, t.id).extra


def test_purge_keeps_mistake_audio(db, user):
    st = MemoryStorage()
    s = make_session(db, user)
    add_turn(db, st, s, 0, "coach", NOW - timedelta(days=40))
    add_mistake(db, st, user, s, f"sessions/{s.id}/fix-0.mp3")
    m2 = add_mistake(db, st, user, s, "mistakes/abc.mp3", "y")
    purge_audio(db, st, NOW)
    assert set(st.objects) == {f"sessions/{s.id}/fix-0.mp3", "mistakes/abc.mp3"}
    db.expire_all()
    assert db.get(Mistake, m2.id).audio_key == "mistakes/abc.mp3"


def test_purge_batches_commit_after_storage_delete(db, user):
    st = MemoryStorage()
    s = make_session(db, user)
    for i in range(5):
        add_turn(db, st, s, i, "learner", NOW - timedelta(days=40))
    assert purge_audio(db, st, NOW, batch_size=2) == 5
    assert st.objects == {}


@pytest.mark.parametrize("days", [30])
def test_purge_boundary_uses_days(db, user, days):
    st = MemoryStorage()
    s = make_session(db, user)
    add_turn(db, st, s, 0, "learner", NOW - timedelta(days=days, seconds=-1))
    assert purge_audio(db, st, NOW, days=days) == 0
