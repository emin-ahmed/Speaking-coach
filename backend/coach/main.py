import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from coach.auth import dev_router
from coach.config import Settings
from coach.content import seed_scenarios
from coach.db import get_db, session_factory
from coach.errors import register_error_handlers
from coach.routers import me, mistakes, reviews, scenarios, sessions
from coach.storage import S3Storage

log = logging.getLogger("coach")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if settings.s3_ensure_bucket:
            S3Storage(settings).ensure_bucket()
        with session_factory(settings.database_url)() as db:
            n = seed_scenarios(db)  # migrations are assumed applied
        log.info("seeded %d scenario file(s)", n)
        yield

    app = FastAPI(title="Speaking coach", lifespan=lifespan)
    app.state.settings = settings
    register_error_handlers(app)

    def _get_db():
        with session_factory(settings.database_url)() as db:
            yield db

    app.dependency_overrides[get_db] = _get_db

    app.include_router(me.router)
    app.include_router(scenarios.router)
    app.include_router(sessions.router)
    app.include_router(mistakes.router)
    app.include_router(reviews.router)
    if settings.dev_auth:
        app.include_router(dev_router)
    return app
