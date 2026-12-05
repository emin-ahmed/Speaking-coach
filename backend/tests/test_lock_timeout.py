import uuid

import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from coach import conversation
from coach.errors import TurnInProgress
from coach.models import PracticeSession, Scenario, User


def test_lock_wait_past_timeout_maps_to_turn_in_progress(engine, monkeypatch):
    """Two real connections: B waits on A's FOR UPDATE, gives up after the lock timeout."""
    monkeypatch.setattr(conversation, "LOCK_TIMEOUT", "200ms")
    uid, sid = uuid.uuid4(), uuid.uuid4()
    with Session(engine) as setup:
        scenario = setup.scalars(select(Scenario)).first()
        setup.add(User(id=uid))
        setup.flush()
        setup.add(PracticeSession(id=sid, user_id=uid, scenario_id=scenario.id, language="fr"))
        setup.commit()
    holder, waiter = Session(engine), Session(engine)
    try:
        conversation.lock_session(holder, sid)  # holds the row lock, never commits
        with pytest.raises(TurnInProgress):
            conversation.lock_session(waiter, sid)
    finally:
        holder.rollback()
        waiter.rollback()
        holder.close()
        waiter.close()
        with Session(engine) as cleanup:
            cleanup.execute(delete(User).where(User.id == uid))  # cascades to the session
            cleanup.commit()
