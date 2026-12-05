"""Daily job: delete conversation audio older than 30 days (text and mistake audio are kept).

Run: uv run python -m coach.jobs.purge_audio
"""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from coach.models import Turn
from coach.storage import Storage

log = logging.getLogger("coach.purge")


def purge_audio(
    db: Session, storage: Storage, now: datetime, days: int = 30, batch_size: int = 200
) -> int:
    """Purge audio of conversation turns (both speakers) older than `days`.

    Each batch deletes its storage objects before nulling and committing its rows, so a crash
    leaves only un-nulled rows, which the next run retries. Mistake audio is never touched.
    """
    cutoff = now - timedelta(days=days)
    total = 0
    while True:
        turns = db.scalars(
            select(Turn)
            .where(Turn.created_at < cutoff, Turn.audio_key.is_not(None))
            .order_by(Turn.created_at, Turn.id)
            .limit(batch_size)
        ).all()
        if not turns:
            return total
        keys: list[str] = []
        for t in turns:
            keys.append(t.audio_key)
            slow = (t.extra or {}).get("slow_audio_key")
            if slow:
                keys.append(slow)
        storage.delete(keys)
        for t in turns:
            t.audio_key = None
            t.extra = {k: v for k, v in (t.extra or {}).items() if k != "slow_audio_key"}
        db.commit()
        total += len(turns)


def main() -> None:
    from coach.config import Settings
    from coach.db import session_factory
    from coach.storage import S3Storage

    logging.basicConfig(level=logging.INFO)
    settings = Settings()
    with session_factory(settings.database_url)() as db:
        n = purge_audio(db, S3Storage(settings), datetime.now(UTC))
    log.info("purged audio of %d turn(s)", n)


if __name__ == "__main__":
    main()
