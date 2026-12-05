import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from coach.ai.hassaniya import check_examples, load_examples
from coach.auth import dev_router
from coach.config import Settings
from coach.content import seed_scenarios
from coach.costs import validate_models
from coach.db import get_db, session_factory
from coach.errors import register_error_handlers
from coach.routers import me, mistakes, reviews, scenarios, sessions
from coach.storage import S3Storage

log = logging.getLogger("coach")


def configure_logging() -> None:
    """INFO lines of the `coach` loggers reach the console under uvicorn.

    uvicorn configures only its own loggers, so the root has no handler and `coach` records
    would be dropped. Skipped when the root is already configured (pytest, another host),
    which avoids double lines; propagation stays on.
    """
    if log.handlers or logging.getLogger().handlers:
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    configure_logging()
    validate_models(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if settings.s3_ensure_bucket:
            S3Storage(settings).ensure_bucket()
        app.state.hassaniya_examples = load_examples()  # once; malformed file stops startup
        check_examples(app.state.hassaniya_examples)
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
