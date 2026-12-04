from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from coach.auth import current_user
from coach.db import get_db
from coach.models import User

router = APIRouter(tags=["me"])


def user_out(user: User) -> dict:
    return {
        "id": str(user.id),
        "interface_language": user.interface_language,
        "level_fr": user.level_fr,
        "level_en": user.level_en,
        "recording_consent_at": user.recording_consent_at,
    }


@router.get("/me")
def get_me(user: User = Depends(current_user)):
    return user_out(user)


@router.post("/me/consent")
def give_consent(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.recording_consent_at is None:
        user.recording_consent_at = datetime.now(UTC)
        db.add(user)
        db.commit()
    return user_out(user)
