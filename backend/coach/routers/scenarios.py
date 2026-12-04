from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from coach.api_schemas import ScenarioList, ScenarioOut
from coach.auth import current_user
from coach.db import get_db
from coach.models import Scenario, User

router = APIRouter(tags=["scenarios"])


@router.get("/scenarios", response_model=ScenarioList)
def list_scenarios(
    language: str | None = None,
    _: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    query = select(Scenario).order_by(Scenario.title)
    if language:
        query = query.where(Scenario.language == language)
    return ScenarioList(items=[ScenarioOut.model_validate(s) for s in db.scalars(query)])
