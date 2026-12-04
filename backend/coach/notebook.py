"""Mistake notebook: the single dedupe/insert path, manual save and the spoken review attempt."""

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from coach.conversation import _decode_clip, lock_session
from coach.costs import add_cost, stt_cost, tts_cost
from coach.errors import AppError, BadRequest, NoSpeech, NotFound
from coach.models import Mistake, PracticeSession, Turn
from coach.providers import LOCALES, Providers
from coach.review import apply_review, new_review_state, normalize, speech_matches

log = logging.getLogger("coach.notebook")

MAX_MANUAL_CHARS = 300


class AlreadyMastered(AppError):
    def __init__(self):
        super().__init__(409, "already_mastered")


def find_mistake(db: Session, user_id: uuid.UUID, language: str, normalized: str) -> Mistake | None:
    return db.scalar(
        select(Mistake).where(
            Mistake.user_id == user_id,
            Mistake.language == language,
            Mistake.normalized == normalized,
        )
    )


def _reuse(m: Mistake, now: datetime, audio_key: str | None) -> None:
    if m.status == "mastered":  # the learner is struggling with it again
        for k, v in new_review_state(now).items():
            setattr(m, k, v)
    if m.audio_key is None and audio_key:
        m.audio_key = audio_key


def upsert_mistake(
    db: Session,
    user_id: uuid.UUID,
    language: str,
    corrected: str,
    *,
    now: datetime | None = None,
    audio_key: str | None = None,
    **fields,
) -> tuple[Mistake, bool]:
    """One notebook entry per (user, language, normalized text); returns (mistake, created).

    An existing entry is reused: mastered ones go back to review, a missing audio is filled in.
    Race-safe: if a concurrent insert wins (unique index), the savepoint is rolled back and the
    winner's row is reused. `fields` are the Mistake columns for a new row (id, original, ...).
    """
    now = now or datetime.now(UTC)
    corrected = corrected.strip()
    norm = normalize(corrected)
    m = find_mistake(db, user_id, language, norm)
    if m is not None:
        _reuse(m, now, audio_key)
        return m, False
    m = Mistake(
        user_id=user_id,
        language=language,
        corrected=corrected,
        normalized=norm,
        audio_key=audio_key,
        **fields,
        **new_review_state(now),
    )
    try:
        with db.begin_nested():
            db.add(m)
            db.flush()
    except IntegrityError:
        m = find_mistake(db, user_id, language, norm)
        if m is None:  # not a dedupe collision: something else is wrong
            raise
        _reuse(m, now, audio_key)
        return m, False
    return m, True


def manual_save(
    db: Session, user_id: uuid.UUID, turn_id: uuid.UUID, text: str, p: Providers
) -> tuple[Mistake, bool]:
    text = text.strip()
    if not text or len(text) > MAX_MANUAL_CHARS:
        raise BadRequest
    turn = db.get(Turn, turn_id)
    session = db.get(PracticeSession, turn.session_id) if turn else None
    if session is None or session.user_id != user_id:
        raise NotFound
    language = session.language

    now = datetime.now(UTC)
    existing = find_mistake(db, user_id, language, normalize(text))
    if existing is not None:  # no LLM, no TTS
        _reuse(existing, now, None)
        db.commit()
        return existing, False

    gloss = p.llm.gloss(text, language)
    mistake_id = uuid.uuid4()
    key = f"mistakes/{mistake_id}.mp3"
    mp3 = p.synthesizer.synthesize(text, LOCALES[language])
    p.storage.put(key, mp3, "audio/mpeg")
    try:
        mistake, created = upsert_mistake(
            db,
            user_id,
            language,
            text,
            now=now,
            audio_key=key,
            id=mistake_id,
            session_id=session.id,
            turn_id=turn.id,
            original=None,
            explanation=gloss.value.gloss,
            category="other",
            source="manual",
        )
        if created:
            locked = lock_session(db, session.id)
            add_cost(locked, gloss.cost_usd + tts_cost(len(text), p.settings), p.settings)
        db.commit()
    except Exception:
        db.rollback()
        p.storage.delete([key])
        raise
    if not created and mistake.audio_key != key:  # a concurrent save won: drop our audio
        p.storage.delete([key])
    return mistake, created


def review_attempt(
    db: Session, user_id: uuid.UUID, mistake_id: uuid.UUID, audio: bytes, p: Providers
) -> tuple[Mistake, str, bool, dict | None]:
    mistake = db.scalar(
        select(Mistake)
        .where(Mistake.id == mistake_id, Mistake.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if mistake is None:
        raise NotFound
    try:
        if mistake.status != "to_review":
            raise AlreadyMastered
        wav = _decode_clip(audio)
        transcript = p.transcriber.transcribe(
            wav, LOCALES[mistake.language], reference_text=mistake.corrected
        )
        said = transcript.text.strip()
        if not said:
            raise NoSpeech
    except Exception:
        db.rollback()  # release the row lock; nothing changed
        raise
    log.info(
        "review stt_cost=%.5f USD mistake_id=%s",
        stt_cost(transcript.audio_seconds, p.settings),
        mistake.id,
    )
    correct = speech_matches(said, mistake.corrected)
    apply_review(mistake, correct, datetime.now(UTC))
    db.commit()
    pron = transcript.pronunciation
    scores = {"accuracy": pron.accuracy, "fluency": pron.fluency} if pron else None
    return mistake, said, correct, scores
