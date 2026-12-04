import uuid

import pytest
from sqlalchemy import select

from coach.models import PracticeSession, Turn
from tests.conftest import auth_headers

OPENING = "Bonjour, bienvenue à la banque. Que puis-je faire pour vous ?"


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
