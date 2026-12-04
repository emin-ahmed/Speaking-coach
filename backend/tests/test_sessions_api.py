import logging
import subprocess
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import httpx
import imageio_ffmpeg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from coach import conversation
from coach.ai.llm import LLMError, LLMRefusal
from coach.ai.schemas import CoachReply
from coach.db import get_db  # noqa: F401
from coach.main import create_app
from coach.models import PracticeSession, Turn, User, utcnow
from coach.providers import Providers, get_providers
from tests.conftest import auth_headers
from tests.fakes import FakeLLM, FakeSynthesizer, FakeTranscriber, MemoryStorage

OPENING = "Bonjour, bienvenue à la banque. Que puis-je faire pour vous ?"


def make_clip(path, seconds: int) -> bytes:
    subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
            "-ac", "1", "-ar", "16000", "-c:a", "aac", "-b:a", "32k", str(path),
        ],
        check=True,
    )  # fmt: skip
    return path.read_bytes()


@pytest.fixture(scope="session")
def clip(tmp_path_factory) -> bytes:
    return make_clip(tmp_path_factory.mktemp("clips") / "short.m4a", 2)


@pytest.fixture(scope="session")
def long_clip(tmp_path_factory) -> bytes:
    data = make_clip(tmp_path_factory.mktemp("clips") / "long.m4a", 61)
    assert len(data) < 1_000_000
    return data


@pytest.fixture
def providers(settings) -> Providers:
    return Providers(
        transcriber=FakeTranscriber(["Je voudrais ouvrir un compte."] * 50),
        synthesizer=FakeSynthesizer(),
        llm=FakeLLM(
            coach=CoachReply(reply="Avez-vous une pièce d'identité ?", scenario_complete=False)
        ),
        storage=MemoryStorage(),
        settings=settings,
    )


@pytest.fixture
def client(client, app, providers):
    app.dependency_overrides[get_providers] = lambda: providers
    return client


def start(client, user) -> dict:
    r = client.post("/sessions", json={"scenario_id": "fr_bank"}, headers=auth_headers(user))
    assert r.status_code == 200, r.text
    return r.json()


def post_turn(client, user, session_id, audio, client_turn_id=None):
    return client.post(
        f"/sessions/{session_id}/turns",
        data={"client_turn_id": str(client_turn_id or uuid.uuid4())},
        files={"audio": ("clip.m4a", audio, "audio/mp4")},
        headers=auth_headers(user),
    )


def count_turns(db, session_id) -> int:
    return len(db.scalars(select(Turn).where(Turn.session_id == uuid.UUID(session_id))).all())


def assert_nothing_stored(db, providers, session_id, turns_before=1, cost_before=None):
    """A failed turn leaves no turn, no cost and no learner/coach audio behind."""
    assert count_turns(db, session_id) == turns_before
    assert set(providers.storage.objects) == {f"sessions/{session_id}/0-coach.mp3"}
    if cost_before is not None:
        db.expire_all()
        session = db.get(PracticeSession, uuid.UUID(session_id))
        assert float(session.ai_cost_usd) == pytest.approx(
            cost_before, abs=1e-5
        )  # column keeps 5 decimals


def test_list_scenarios(client, user):
    r = client.get("/scenarios?language=fr", headers=auth_headers(user))
    assert r.status_code == 200
    items = r.json()["items"]
    assert any(s["id"] == "fr_bank" and s["title"] == "À la banque" for s in items)
    assert set(items[0]) == {"id", "language", "title", "goal"}
    assert client.get("/scenarios?language=en", headers=auth_headers(user)).json()["items"] == []


def test_start_session_returns_opening_turn(client, user, providers):
    body = start(client, user)
    turn = body["turns"][0]
    assert turn["idx"] == 0 and turn["speaker"] == "coach" and turn["text"] == OPENING
    assert turn["audio_url"]
    sid = body["session"]["id"]
    assert body["session"]["status"] == "active" and body["session"]["ai_cost_usd"] > 0
    assert providers.storage.objects[f"sessions/{sid}/0-coach.mp3"][1] == "audio/mpeg"


def test_start_session_requires_consent(client, db):
    u = User()
    db.add(u)
    db.commit()
    r = client.post("/sessions", json={"scenario_id": "fr_bank"}, headers=auth_headers(u))
    assert r.status_code == 403 and r.json() == {"error": "consent_required"}


def test_start_session_unknown_scenario(client, user):
    r = client.post("/sessions", json={"scenario_id": "nope"}, headers=auth_headers(user))
    assert r.status_code == 404 and r.json()["error"] == "not_found"


def test_validation_error_shape(client, user):
    r = client.post("/sessions", json={}, headers=auth_headers(user))
    assert r.status_code == 422 and r.json() == {"error": "bad_request"}


def test_learner_turn_happy_path(client, user, clip, providers, caplog):
    sid = start(client, user)["session"]["id"]
    with caplog.at_level(logging.INFO, logger="coach.conversation"):
        r = post_turn(client, user, sid, clip)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["learner"]["text"] == "Je voudrais ouvrir un compte."
    assert body["coach"]["text"] == "Avez-vous une pièce d'identité ?"
    assert (body["learner"]["idx"], body["coach"]["idx"]) == (1, 2)
    assert body["learner"]["audio_url"] and body["coach"]["audio_url"]
    assert body["scenario_complete"] is False
    assert f"sessions/{sid}/1-learner.m4a" in providers.storage.objects
    assert providers.storage.objects[f"sessions/{sid}/1-learner.m4a"][1] == "audio/mp4"
    assert f"sessions/{sid}/2-coach.mp3" in providers.storage.objects
    ctx = providers.llm.calls[0][1]
    assert ctx.level == "A2" and ctx.scenario_title == "À la banque"
    assert [t.text for t in ctx.turns][-1] == "Je voudrais ouvrir un compte."
    line = next(m for m in caplog.messages if m.startswith("turn done"))
    for field in ("session_id=", "stt_ms=", "llm_ms=", "tts_ms=", "total_ms="):
        assert field in line


def test_turn_cost_is_stt_plus_llm_plus_tts(client, user, clip, db, settings):
    started = start(client, user)["session"]
    opening_cost = started["ai_cost_usd"]
    post_turn(client, user, started["id"], clip)
    session = db.get(PracticeSession, uuid.UUID(started["id"]))
    db.refresh(session)
    expected = (
        1.0 / 60 * settings.stt_usd_per_minute  # FakeTranscriber reports 1 s
        + 0.001  # FakeLLM cost
        + len("Avez-vous une pièce d'identité ?") / 1e6 * settings.tts_usd_per_million_chars
    )
    assert float(session.ai_cost_usd) - opening_cost == pytest.approx(expected, abs=1e-5)


def test_turn_retry_is_idempotent(client, user, clip, providers, db):
    sid = start(client, user)["session"]["id"]
    cid = uuid.uuid4()
    first = post_turn(client, user, sid, clip, cid).json()
    second = post_turn(client, user, sid, clip, cid).json()
    assert first == second
    assert first["learner"]["id"] == second["learner"]["id"]
    assert len(providers.llm.calls) == 1
    assert len(providers.transcriber.calls) == 1
    assert count_turns(db, sid) == 3


def test_no_speech_returns_422_and_stores_nothing(client, user, clip, providers, db):
    started = start(client, user)["session"]
    sid, cost = started["id"], started["ai_cost_usd"]
    providers.transcriber.texts = [""]
    r = post_turn(client, user, sid, clip)
    assert r.status_code == 422 and r.json() == {"error": "no_speech"}
    assert providers.llm.calls == []
    assert_nothing_stored(db, providers, sid, cost_before=cost)
    r = post_turn(client, user, sid, b"garbage bytes, not audio")
    assert r.status_code == 422 and r.json()["error"] == "no_speech"
    assert_nothing_stored(db, providers, sid, cost_before=cost)


def test_audio_too_long_rejected(client, user, long_clip, providers):
    sid = start(client, user)["session"]["id"]
    r = post_turn(client, user, sid, long_clip)
    assert r.status_code == 413 and r.json() == {"error": "audio_too_long"}
    assert providers.transcriber.calls == []


def test_oversized_upload_rejected_before_decoding(client, user, providers):
    sid = start(client, user)["session"]["id"]
    r = post_turn(client, user, sid, b"\0" * 1_000_001)
    assert r.status_code == 413 and r.json()["error"] == "audio_too_long"


@pytest.mark.parametrize("reason", ["cost", "duration", "turns"])
def test_limits_block_next_turn(client, user, clip, db, settings, providers, reason):
    sid = start(client, user)["session"]["id"]
    session = db.get(PracticeSession, uuid.UUID(sid))
    if reason == "cost":
        session.ai_cost_usd = settings.session_cost_cap_usd
    elif reason == "duration":
        session.started_at = utcnow() - timedelta(seconds=601)
    else:
        for i in range(settings.session_max_learner_turns):
            db.add(
                Turn(
                    session_id=session.id, idx=100 + i, speaker="learner", kind="practice", text="x"
                )
            )
    db.commit()
    turns_before = count_turns(db, sid)
    r = post_turn(client, user, sid, clip)
    assert r.status_code == 409
    assert r.json() == {"error": "session_limit", "reason": reason}
    assert providers.llm.calls == [] and providers.transcriber.calls == []
    assert count_turns(db, sid) == turns_before
    assert set(providers.storage.objects) == {f"sessions/{sid}/0-coach.mp3"}


def test_cost_warning_logged_once(client, user, clip, db, settings, caplog):
    sid = start(client, user)["session"]["id"]
    session = db.get(PracticeSession, uuid.UUID(sid))
    session.ai_cost_usd = settings.session_cost_cap_usd * 0.8
    db.commit()
    with caplog.at_level(logging.WARNING, logger="coach.costs"):
        post_turn(client, user, sid, clip)
        post_turn(client, user, sid, clip)
    assert len([m for m in caplog.messages if "cost cap" in m]) == 1


def test_other_users_session_is_404(client, user, clip, db):
    sid = start(client, user)["session"]["id"]
    other = User(recording_consent_at=utcnow())
    db.add(other)
    db.commit()
    r = post_turn(client, other, sid, clip)
    assert r.status_code == 404 and r.json() == {"error": "not_found"}


def test_ended_session_rejects_turns(client, user, clip, db):
    sid = start(client, user)["session"]["id"]
    db.get(PracticeSession, uuid.UUID(sid)).status = "ended"
    db.commit()
    r = post_turn(client, user, sid, clip)
    assert r.status_code == 409 and r.json() == {"error": "session_ended"}


def test_refusal_maps_to_502(client, user, clip, providers, db):
    started = start(client, user)["session"]
    sid, cost = started["id"], started["ai_cost_usd"]
    providers.llm.raise_on["coach_reply"] = LLMRefusal("no")
    r = post_turn(client, user, sid, clip)
    assert r.status_code == 502 and r.json() == {"error": "coach_unavailable"}
    assert_nothing_stored(db, providers, sid, cost_before=cost)


@pytest.mark.parametrize(
    "error", [LLMError("truncated"), httpx.ConnectError("down")], ids=["llm", "httpx"]
)
def test_provider_errors_map_to_503(client, user, clip, providers, db, error):
    started = start(client, user)["session"]
    sid, cost = started["id"], started["ai_cost_usd"]
    providers.llm.raise_on["coach_reply"] = error
    r = post_turn(client, user, sid, clip)
    assert r.status_code == 503 and r.json() == {"error": "provider_unavailable"}
    assert_nothing_stored(db, providers, sid, cost_before=cost)


def test_retry_after_cap_returns_existing_pair(client, user, clip, db, settings, providers):
    sid = start(client, user)["session"]["id"]
    cid = uuid.uuid4()
    first = post_turn(client, user, sid, clip, cid).json()
    db.get(PracticeSession, uuid.UUID(sid)).ai_cost_usd = settings.session_cost_cap_usd
    db.commit()
    again = post_turn(client, user, sid, clip, cid)
    assert again.status_code == 200 and again.json() == first
    assert post_turn(client, user, sid, clip).status_code == 409  # a new clip is blocked
    assert len(providers.llm.calls) == 1


def test_same_id_integrity_race_returns_existing_pair(
    client, user, clip, db, providers, monkeypatch
):
    sid = start(client, user)["session"]["id"]
    cid = uuid.uuid4()
    first = post_turn(client, user, sid, clip, cid).json()
    real = conversation._existing_pair
    seen = []

    def blind_first(*a):  # the pre-check misses it, as in a race; the commit then conflicts
        seen.append(1)
        return None if len(seen) == 1 else real(*a)

    monkeypatch.setattr(conversation, "_existing_pair", blind_first)
    again = post_turn(client, user, sid, clip, cid)
    assert again.status_code == 200 and again.json() == first
    assert count_turns(db, sid) == 3


def test_idx_conflict_maps_to_409_turn_in_progress(client, user, clip, db, providers, monkeypatch):
    sid = start(client, user)["session"]["id"]
    assert post_turn(client, user, sid, clip).status_code == 200
    real = conversation.list_turns
    monkeypatch.setattr(conversation, "list_turns", lambda *a: real(*a)[:-1])  # stale view
    r = post_turn(client, user, sid, clip)
    assert r.status_code == 409 and r.json() == {"error": "turn_in_progress"}
    assert count_turns(db, sid) == 3


class SlowSynthesizer(FakeSynthesizer):
    def synthesize(self, text, locale, slow=False):
        time.sleep(0.4)  # hold the session lock long enough for the other request to queue
        return super().synthesize(text, locale, slow)


def test_concurrent_turns_are_serialized(engine, settings, clip):
    """Real concurrency: separate DB sessions that commit (no rollback-per-test fixture)."""
    providers = Providers(
        transcriber=FakeTranscriber(["Un."] * 4),
        synthesizer=SlowSynthesizer(),
        llm=FakeLLM(),
        storage=MemoryStorage(),
        settings=settings,
    )
    app = create_app(settings)  # default get_db: one DB session per request
    app.dependency_overrides[get_providers] = lambda: providers
    with Session(engine) as s:
        user = User(recording_consent_at=utcnow())
        s.add(user)
        s.commit()
        headers = auth_headers(user)
        user_id = user.id
    try:
        c = TestClient(app)
        sid = c.post("/sessions", json={"scenario_id": "fr_bank"}, headers=headers).json()[
            "session"
        ]["id"]
        with ThreadPoolExecutor(2) as pool:
            futures = [
                pool.submit(
                    lambda: TestClient(app).post(
                        f"/sessions/{sid}/turns",
                        data={"client_turn_id": str(uuid.uuid4())},
                        files={"audio": ("c.m4a", clip, "audio/mp4")},
                        headers=headers,
                    )
                )
                for _ in range(2)
            ]
            results = [f.result() for f in futures]
        assert [r.status_code for r in results] == [200, 200], [r.text for r in results]
        idxs = sorted((r.json()["learner"]["idx"], r.json()["coach"]["idx"]) for r in results)
        assert idxs == [(1, 2), (3, 4)]
        assert len(providers.llm.calls) == 2
        with Session(engine) as s:
            session = s.get(PracticeSession, uuid.UUID(sid))
            per_turn = (
                1.0 / 60 * settings.stt_usd_per_minute
                + 0.001
                + len("Bonjour !") / 1e6 * settings.tts_usd_per_million_chars
            )
            opening = len(OPENING) / 1e6 * settings.tts_usd_per_million_chars
            assert float(session.ai_cost_usd) == pytest.approx(opening + 2 * per_turn, abs=1e-5)
        assert sorted(providers.storage.objects) == sorted(
            f"sessions/{sid}/{i}-{who}.{ext}"
            for i, who, ext in [
                (0, "coach", "mp3"), (1, "learner", "m4a"), (2, "coach", "mp3"),
                (3, "learner", "m4a"), (4, "coach", "mp3"),
            ]
        )  # fmt: skip
    finally:
        with Session(engine) as s:
            s.delete(s.get(User, user_id))  # cascades to sessions and turns
            s.commit()
