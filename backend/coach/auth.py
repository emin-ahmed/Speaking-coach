import uuid
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from coach.api_schemas import UserOut
from coach.config import Settings
from coach.db import get_db
from coach.models import User

TOKEN_DAYS = 30
bearer = HTTPBearer(auto_error=False)


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def create_token(user_id: uuid.UUID, secret: str | None = None) -> str:
    secret = secret or Settings().jwt_secret
    exp = datetime.now(UTC) + timedelta(days=TOKEN_DAYS)
    return jwt.encode({"sub": str(user_id), "exp": exp}, secret, algorithm="HS256")


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    if creds is None:
        raise HTTPException(401, "missing token")
    try:
        payload = jwt.decode(creds.credentials, settings.jwt_secret, algorithms=["HS256"])
        user = db.get(User, uuid.UUID(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "invalid token") from None
    if user is None:
        raise HTTPException(401, "unknown user")
    return user


dev_router = APIRouter(prefix="/dev", tags=["dev"])


@dev_router.post("/login")
def dev_login(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    user = User()
    db.add(user)
    db.commit()
    return {
        "token": create_token(user.id, settings.jwt_secret),
        "user": UserOut.model_validate(user),
    }
