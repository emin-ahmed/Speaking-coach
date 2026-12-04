import logging
import subprocess
import uuid
from datetime import timedelta

import httpx
import imageio_ffmpeg
import pytest
from sqlalchemy import select

from coach.ai.llm import LLMError, LLMRefusal
from coach.ai.schemas import CoachReply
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
    sid = start(client, user)["session"]["id"]
    providers.transcriber.texts = [""]
    r = post_turn(client, user, sid, clip)
    assert r.status_code == 422 and r.json() == {"error": "no_speech"}
    assert providers.llm.calls == []
    assert count_turns(db, sid) == 1
    r = post_turn(client, user, sid, b"garbage bytes, not audio")
    assert r.status_code == 422 and r.json()["error"] == "no_speech"
    assert count_turns(db, sid) == 1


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
def test_limits_block_next_turn(client, user, clip, db, settings, reason):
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
    r = post_turn(client, user, sid, clip)
    assert r.status_code == 409
    assert r.json() == {"error": "session_limit", "reason": reason}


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
    sid = start(client, user)["session"]["id"]
    providers.llm.raise_on["coach_reply"] = LLMRefusal("no")
    r = post_turn(client, user, sid, clip)
    assert r.status_code == 502 and r.json() == {"error": "coach_unavailable"}
    assert count_turns(db, sid) == 1


@pytest.mark.parametrize(
    "error", [LLMError("truncated"), httpx.ConnectError("down")], ids=["llm", "httpx"]
)
def test_provider_errors_map_to_503(client, user, clip, providers, db, error):
    sid = start(client, user)["session"]["id"]
    providers.llm.raise_on["coach_reply"] = error
    r = post_turn(client, user, sid, clip)
    assert r.status_code == 503 and r.json() == {"error": "provider_unavailable"}
    assert count_turns(db, sid) == 1
