from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from coach.api_schemas import UserOut
from coach.auth import current_user
from coach.db import get_db
from coach.models import User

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
