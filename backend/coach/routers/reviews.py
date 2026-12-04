from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from coach.api_schemas import MistakeList, ReviewSummary, mistake_out
from coach.auth import current_user
from coach.db import get_db
from coach.models import Mistake, User
from coach.providers import Providers, get_providers
from coach.review import estimate_minutes

router = APIRouter(tags=["reviews"])

DUE_LIMIT = 20


def _due(user: User, language: str | None):
    cond = [
        Mistake.user_id == user.id,
        Mistake.status == "to_review",
        Mistake.due_at <= datetime.now(UTC),
    ]
    if language:
        cond.append(Mistake.language == language)
    return cond


@router.get("/reviews/summary", response_model=ReviewSummary)
def summary(
    language: str | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    n = db.scalar(select(func.count()).select_from(Mistake).where(*_due(user, language))) or 0
    return ReviewSummary(due_count=n, minutes=estimate_minutes(n))


@router.get("/reviews/due", response_model=MistakeList)
def due(
    language: str | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    p: Providers = Depends(get_providers),
):
    rows = db.scalars(
        select(Mistake)
        .where(*_due(user, language))
        .order_by(Mistake.due_at, Mistake.id)
        .limit(DUE_LIMIT)
    )
    return MistakeList(items=[mistake_out(m, p.storage) for m in rows])
