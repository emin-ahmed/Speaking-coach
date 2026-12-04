import logging
import time
import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, object_session

from coach.ai.context import ConversationContext, TurnView
from coach.costs import add_cost, check_limits, stt_cost, tts_cost
from coach.errors import (
    AudioTooLong,
    ConsentRequired,
    NoSpeech,
    NotFound,
    SessionEnded,
    TurnInProgress,
)
from coach.models import PracticeSession, Scenario, Turn, User
from coach.providers import LOCALES, Providers
from coach.speech.audio import AudioError, to_wav16k, wav_seconds

log = logging.getLogger("coach.conversation")

MAX_UPLOAD_BYTES = 1_000_000
MAX_AUDIO_SECONDS = 60.0


def audio_key(session_id: uuid.UUID, idx: int, speaker: str) -> str:
    ext = "m4a" if speaker == "learner" else "mp3"
    return f"sessions/{session_id}/{idx}-{speaker}.{ext}"


def list_turns(db: Session, session_id: uuid.UUID) -> list[Turn]:
    return list(db.scalars(select(Turn).where(Turn.session_id == session_id).order_by(Turn.idx)))


def build_context(session: PracticeSession, turns: list[Turn]) -> ConversationContext:
    db = object_session(session)
    scenario = db.get(Scenario, session.scenario_id)
    user = db.get(User, session.user_id)
    level = user.level_fr if session.language == "fr" else user.level_en
    views = [
        TurnView(
            idx=t.idx,
            speaker=t.speaker,
            kind=t.kind if t.kind == "help" else ("coach" if t.speaker == "coach" else "practice"),
            text=t.text,
        )
        for t in turns
    ]
    return ConversationContext(
        language=session.language,
        level=level,
        scenario_title=scenario.title,
        scenario_goal=scenario.goal,
        coach_instructions=scenario.coach_instructions,
        turns=views,
    )


def start_session(
    db: Session, user: User, scenario_id: str, p: Providers
) -> tuple[PracticeSession, Turn]:
    if user.recording_consent_at is None:
        raise ConsentRequired
    scenario = db.get(Scenario, scenario_id)
    if scenario is None:
        raise NotFound
    session = PracticeSession(
        id=uuid.uuid4(),
        user_id=user.id,
        scenario_id=scenario.id,
        language=scenario.language,
        started_at=datetime.now(UTC),
        ai_cost_usd=Decimal(0),
        cost_warned=False,
    )
    mp3 = p.synthesizer.synthesize(scenario.opening_line, LOCALES[scenario.language])
    key = audio_key(session.id, 0, "coach")
    p.storage.put(key, mp3, "audio/mpeg")
    turn = Turn(
        session_id=session.id,
        idx=0,
        speaker="coach",
        kind="practice",
        text=scenario.opening_line,
        audio_key=key,
    )
    db.add(session)
    db.flush()  # sessions row before the turn that references it
    db.add(turn)
    add_cost(session, tts_cost(len(scenario.opening_line), p.settings), p.settings)
    db.commit()
    return session, turn


def lock_session(db: Session, session_id: uuid.UUID) -> PracticeSession:
    """Re-load the session row with SELECT ... FOR UPDATE (released on commit/rollback).

    Serializes turns per session: concurrent requests wait here, then see fresh state
    (turns, idx, ai_cost_usd).
    """
    session = db.scalar(
        select(PracticeSession)
        .where(PracticeSession.id == session_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if session is None:
        raise NotFound
    return session


def _existing_pair(
    db: Session, session_id: uuid.UUID, client_turn_id: uuid.UUID
) -> tuple[Turn, Turn, bool] | None:
    learner = db.scalar(
        select(Turn).where(Turn.session_id == session_id, Turn.client_turn_id == client_turn_id)
    )
    if learner is None:
        return None
    coach = db.scalar(
        select(Turn).where(Turn.session_id == session_id, Turn.idx == learner.idx + 1)
    )
    if coach is None:  # cannot happen: both turns are inserted in one commit
        return None
    return learner, coach, bool((coach.extra or {}).get("scenario_complete"))


def _ms(start: float) -> int:
    return round((time.perf_counter() - start) * 1000)


def learner_turn(
    db: Session, session: PracticeSession, client_turn_id: uuid.UUID, audio: bytes, p: Providers
) -> tuple[Turn, Turn, bool]:
    t0 = time.perf_counter()
    session = lock_session(db, session.id)
    existing = _existing_pair(db, session.id, client_turn_id)
    if existing:
        return existing
    if session.status != "active":
        raise SessionEnded

    turns = list_turns(db, session.id)
    practice_turns = sum(1 for t in turns if t.speaker == "learner" and t.kind == "practice")
    check_limits(session, practice_turns, datetime.now(UTC), p.settings)

    if len(audio) > MAX_UPLOAD_BYTES:
        raise AudioTooLong
    try:
        wav = to_wav16k(audio)
        clip_seconds = wav_seconds(wav)
    except AudioError:
        raise NoSpeech from None
    if clip_seconds > MAX_AUDIO_SECONDS:
        raise AudioTooLong

    locale = LOCALES[session.language]
    t = time.perf_counter()
    transcript = p.transcriber.transcribe(wav, locale)
    stt_ms = _ms(t)
    if not transcript.text.strip():
        raise NoSpeech

    idx = turns[-1].idx + 1 if turns else 0
    learner = Turn(
        id=uuid.uuid4(),
        session_id=session.id,
        idx=idx,
        client_turn_id=client_turn_id,
        speaker="learner",
        kind="practice",
        text=transcript.text,
        audio_key=audio_key(session.id, idx, "learner"),
        pronunciation=(
            {
                "accuracy": transcript.pronunciation.accuracy,
                "fluency": transcript.pronunciation.fluency,
            }
            if transcript.pronunciation
            else None
        ),
    )
    ctx = build_context(session, [*turns, learner])
    t = time.perf_counter()
    result = p.llm.coach_reply(ctx)
    llm_ms = _ms(t)
    reply = result.value

    t = time.perf_counter()
    mp3 = p.synthesizer.synthesize(reply.reply, locale)
    tts_ms = _ms(t)

    coach = Turn(
        id=uuid.uuid4(),
        session_id=session.id,
        idx=idx + 1,
        speaker="coach",
        kind="practice",
        text=reply.reply,
        extra={"scenario_complete": reply.scenario_complete},
        audio_key=audio_key(session.id, idx + 1, "coach"),
    )
    p.storage.put(learner.audio_key, audio, "audio/mp4")
    p.storage.put(coach.audio_key, mp3, "audio/mpeg")

    cost = (
        stt_cost(transcript.audio_seconds, p.settings)
        + result.cost_usd
        + tts_cost(len(reply.reply), p.settings)
    )
    add_cost(session, cost, p.settings)
    db.add_all([learner, coach])
    try:
        db.commit()
    except IntegrityError:
        # A concurrent retry of the same clip won the race: return its pair.
        db.rollback()
        existing = _existing_pair(db, session.id, client_turn_id)
        if existing is None:
            # Same (session_id, idx) taken by another turn: should be impossible under the lock.
            raise TurnInProgress from None
        return existing
    log.info(
        "turn done session_id=%s stt_ms=%d llm_ms=%d tts_ms=%d total_ms=%d",
        session.id,
        stt_ms,
        llm_ms,
        tts_ms,
        _ms(t0),
    )
    return learner, coach, reply.scenario_complete
