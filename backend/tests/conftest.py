import os
import uuid
from collections.abc import Iterator

import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from coach.auth import create_token
from coach.config import Settings
from coach.content import seed_scenarios
from coach.db import Base, get_db
from coach.main import create_app
from coach.models import User, utcnow

_env = dotenv_values(".env")
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or _env.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://coach:coach@localhost:5435/coach_test"
)
TEST_JWT_SECRET = "test-secret-0123456789-0123456789-abcdef"


def make_settings(**overrides) -> Settings:
    values = {
        "database_url": TEST_DATABASE_URL,
        "jwt_secret": TEST_JWT_SECRET,
        "dev_auth": True,
        "s3_endpoint": "http://localhost:9000",
        "s3_public_endpoint": "http://localhost:9000",
        "s3_bucket": "coach-test",
        "s3_key": "minio",
        "s3_secret": "minio12345",
        "azure_speech_key": "test",
        "azure_speech_region": "westeurope",
        "stt_usd_per_minute": 0.0167,
        "tts_usd_per_million_chars": 15.0,
        "session_max_seconds": 600,
        "session_max_learner_turns": 40,
        "session_cost_cap_usd": 0.30,
        "s3_ensure_bucket": False,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


@pytest.fixture(scope="session")
def engine():
    engine = create_engine(TEST_DATABASE_URL)
    dbname = engine.url.database or ""
    if not dbname.endswith("_test"):
        raise RuntimeError(f"refusing to drop tables in non-test database {dbname!r}")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with Session(engine) as seed_db:
        seed_scenarios(seed_db)
    yield engine
    engine.dispose()


@pytest.fixture
def db(engine) -> Iterator[Session]:
    conn = engine.connect()
    trans = conn.begin()
    session = Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
    yield session
    session.close()
    trans.rollback()
    conn.close()


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def app(settings, db):
    app = create_app(settings)
    app.dependency_overrides[get_db] = lambda: db
    return app


@pytest.fixture
def client(app) -> TestClient:
    return TestClient(app)


@pytest.fixture
def user(db) -> User:
    u = User(id=uuid.uuid4(), recording_consent_at=utcnow())
    db.add(u)
    db.commit()
    return u


def auth_headers(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_token(user.id, TEST_JWT_SECRET)}"}
