from fastapi import FastAPI

from coach.auth import dev_router
from coach.config import Settings
from coach.db import get_db, session_factory
from coach.routers import me


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(title="Speaking coach")
    app.state.settings = settings

    def _get_db():
        with session_factory(settings.database_url)() as db:
            yield db

    app.dependency_overrides[get_db] = _get_db

    app.include_router(me.router)
    if settings.dev_auth:
        app.include_router(dev_router)
    return app
