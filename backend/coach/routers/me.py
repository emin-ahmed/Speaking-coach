from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from coach.api_schemas import UserOut
from coach.auth import current_user
from coach.db import get_db
from coach.models import Mistake, PracticeSession, Turn, User
from coach.providers import Providers, get_providers

router = APIRouter(tags=["me"])


@router.get("/me", response_model=UserOut)
def get_me(user: User = Depends(current_user)):
    return user


@router.post("/me/consent", response_model=UserOut)
def give_consent(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.recording_consent_at is None:
        user.recording_consent_at = datetime.now(UTC)
        db.add(user)
        db.commit()
    return user


@router.delete("/me/recordings")
def delete_recordings(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    providers: Providers = Depends(get_providers),
):
    """Remove the learner's own voice; text stays. Storage first so a failure can be retried."""
    turns = db.scalars(
        select(Turn)
        .join(PracticeSession, Turn.session_id == PracticeSession.id)
        .where(
            PracticeSession.user_id == user.id,
            Turn.speaker == "learner",
            Turn.audio_key.is_not(None),
        )
    ).all()
    providers.storage.delete([t.audio_key for t in turns])
    for t in turns:
        t.audio_key = None
    db.commit()
    return {"deleted": len(turns)}


@router.delete("/me", status_code=204)
def delete_account(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    providers: Providers = Depends(get_providers),
):
    """Delete all storage objects, then the user row; the DB cascade removes the rest."""
    session_ids = db.scalars(select(PracticeSession.id).where(PracticeSession.user_id == user.id))
    for sid in session_ids.all():
        providers.storage.delete_prefix(f"sessions/{sid}/")
    mistake_keys = db.scalars(
        select(Mistake.audio_key).where(Mistake.user_id == user.id, Mistake.audio_key.is_not(None))
    ).all()
    providers.storage.delete(list(mistake_keys))
    db.execute(delete(User).where(User.id == user.id))
    db.commit()
    return Response(status_code=204)
