import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from coach import conversation, feedback
from coach.api_schemas import (
    FeedbackOut,
    HelpOut,
    HintOut,
    RepeatOut,
    SessionStartOut,
    TurnPairOut,
    feedback_out,
    session_out,
    turn_out,
)
from coach.auth import current_user
from coach.db import get_db
from coach.errors import FeedbackNotRetryable, NotFound, SessionActive
from coach.models import PracticeSession, User
from coach.providers import Providers, get_providers

router = APIRouter(tags=["sessions"])


class StartBody(BaseModel):
    scenario_id: str


def get_owned_session(db: Session, session_id: uuid.UUID, user: User) -> PracticeSession:
    session = db.get(PracticeSession, session_id)
    if session is None or session.user_id != user.id:
        raise NotFound
    return session


@router.post("/sessions", response_model=SessionStartOut)
def start_session(
    body: StartBody,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    p: Providers = Depends(get_providers),
):
    session, opening = conversation.start_session(db, user, body.scenario_id, p)
    return SessionStartOut(session=session_out(session), turns=[turn_out(opening, p.storage)])


@router.post("/sessions/{session_id}/turns", response_model=TurnPairOut)
def post_turn(
    session_id: uuid.UUID,
    client_turn_id: Annotated[uuid.UUID, Form()],
    audio: Annotated[UploadFile, File()],
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    p: Providers = Depends(get_providers),
):
    session = get_owned_session(db, session_id, user)
    # Read at most cap+1 bytes: one byte over is enough to reject. Starlette has already spooled
    # the whole body to a temp file by now, so the size limit must also be enforced at the proxy.
    data = audio.file.read(conversation.MAX_UPLOAD_BYTES + 1)
    learner, coach, complete = conversation.learner_turn(db, session, client_turn_id, data, p)
    return TurnPairOut(
        learner=turn_out(learner, p.storage),
        coach=turn_out(coach, p.storage),
        scenario_complete=complete,
    )


@router.post("/sessions/{session_id}/help", response_model=HelpOut)
def post_help(
    session_id: uuid.UUID,
    client_turn_id: Annotated[uuid.UUID, Form()],
    text: Annotated[str | None, Form()] = None,
    audio: Annotated[UploadFile | None, File()] = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    p: Providers = Depends(get_providers),
):
    session = get_owned_session(db, session_id, user)
    data = audio.file.read(conversation.MAX_UPLOAD_BYTES + 1) if audio is not None else None
    question, answer = conversation.help_turn(
        db, session, client_turn_id, text=text, audio=data, p=p
    )
    return HelpOut(question=turn_out(question, p.storage), answer=turn_out(answer, p.storage))


@router.post("/sessions/{session_id}/hint", response_model=HintOut)
def post_hint(
    session_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    p: Providers = Depends(get_providers),
):
    session = get_owned_session(db, session_id, user)
    h = conversation.hint(db, session, p)
    return HintOut(hint=h.hint, gloss=h.gloss)


@router.post("/sessions/{session_id}/repeat", response_model=RepeatOut)
def post_repeat(
    session_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    p: Providers = Depends(get_providers),
):
    session = get_owned_session(db, session_id, user)
    return RepeatOut(audio_url=conversation.repeat_last(db, session, p))


@router.post("/sessions/{session_id}/end", response_model=FeedbackOut)
def post_end(
    session_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    p: Providers = Depends(get_providers),
):
    session = get_owned_session(db, session_id, user)
    session = feedback.end_session(db, session, p)
    return feedback_out(session, p.storage)


@router.get("/sessions/{session_id}/feedback", response_model=FeedbackOut)
def get_feedback(
    session_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    p: Providers = Depends(get_providers),
):
    session = get_owned_session(db, session_id, user)
    if session.status == "active":
        raise SessionActive
    return feedback_out(session, p.storage)


@router.post("/sessions/{session_id}/feedback", response_model=FeedbackOut)
def retry_feedback(
    session_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    p: Providers = Depends(get_providers),
):
    session = get_owned_session(db, session_id, user)
    session = conversation.lock_session(db, session.id)
    if session.status != "feedback_failed":
        db.rollback()
        raise FeedbackNotRetryable
    feedback.generate_feedback(db, session, p)
    db.refresh(session)
    return feedback_out(session, p.storage)
