from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


_engines: dict[str, sessionmaker] = {}


def session_factory(database_url: str) -> sessionmaker:
    if database_url not in _engines:
        engine = create_engine(database_url, pool_pre_ping=True)
        _engines[database_url] = sessionmaker(engine, expire_on_commit=False)
    return _engines[database_url]


def get_db() -> Iterator[Session]:
    """FastAPI dependency; create_app overrides it to use the app's settings."""
    raise RuntimeError("get_db is not configured; use create_app()")
