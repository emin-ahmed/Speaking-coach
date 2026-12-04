import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from coach import conversation, notebook
from coach.api_schemas import MistakeList, MistakeOut, ReviewResultOut, mistake_out
from coach.auth import current_user
from coach.db import get_db
from coach.models import Mistake, User
from coach.providers import Providers, get_providers

router = APIRouter(tags=["mistakes"])


class SaveBody(BaseModel):
    turn_id: uuid.UUID
    text: str


@router.get("/mistakes", response_model=MistakeList)
def list_mistakes(
    filter: Literal["all", "to_review", "mastered"] = "all",
    language: str | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    p: Providers = Depends(get_providers),
):
    query = select(Mistake).where(Mistake.user_id == user.id)
    if filter != "all":
        query = query.where(Mistake.status == filter)
    if language:
        query = query.where(Mistake.language == language)
    rows = db.scalars(query.order_by(Mistake.created_at.desc(), Mistake.id))
    return MistakeList(items=[mistake_out(m, p.storage) for m in rows])


@router.post("/mistakes", response_model=MistakeOut, status_code=201)
def save_mistake(
    body: SaveBody,
    response: Response,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    p: Providers = Depends(get_providers),
):
    mistake, created = notebook.manual_save(db, user.id, body.turn_id, body.text, p)
    if not created:
        response.status_code = 200
    return mistake_out(mistake, p.storage)


@router.post("/mistakes/{mistake_id}/review", response_model=ReviewResultOut)
def review_mistake(
    mistake_id: uuid.UUID,
    audio: Annotated[UploadFile, File()],
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    p: Providers = Depends(get_providers),
):
    data = audio.file.read(conversation.MAX_UPLOAD_BYTES + 1)
    mistake, said, correct, scores = notebook.review_attempt(db, user.id, mistake_id, data, p)
    return ReviewResultOut(
        said=said,
        correct=correct,
        status=mistake.status,
        due_at=mistake.due_at,
        pronunciation=scores,
    )
