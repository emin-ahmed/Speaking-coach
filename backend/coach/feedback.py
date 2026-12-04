import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from coach.ai.schemas import Correction, Feedback
from coach.conversation import build_context, list_turns, lock_session
from coach.costs import add_cost, tts_cost
from coach.models import Mistake, PracticeSession, Turn
from coach.providers import LOCALES, Providers
from coach.review import new_review_state, normalize

log = logging.getLogger("coach.feedback")

MAX_CORRECTIONS = 5
MAX_NEW_WORDS = 5


def _clean(corrections: list[Correction]) -> list[tuple[Correction, str]]:
    """Drop empty corrections and duplicates within the batch; pair each with its normalized form."""
    seen: set[str] = set()
    out = []
    for c in corrections:
        if not c.corrected.strip():
            continue
        norm = normalize(c.corrected)
        if not norm or norm in seen:
            continue
        seen.add(norm)
        out.append((c, norm))
    return out


def _existing(db: Session, session: PracticeSession, norms: list[str]) -> dict[str, Mistake]:
    if not norms:
        return {}
    rows = db.scalars(
        select(Mistake).where(
            Mistake.user_id == session.user_id,
            Mistake.language == session.language,
            Mistake.normalized.in_(norms),
        )
    )
    found: dict[str, Mistake] = {}
    for m in rows:
        found.setdefault(m.normalized, m)
    return found


def save_corrections(
    db: Session,
    session: PracticeSession,
    corrections: list[Correction],
    audio_keys: list[str | None],
) -> list[Mistake]:
    """One notebook entry per (user, language, normalized text); returns mistakes aligned with
    the cleaned corrections. `audio_keys` is aligned with the *cleaned* list (see _clean)."""
    items = _clean(corrections)
    existing = _existing(db, session, [n for _, n in items])
    learner_turns = {
        t.idx: t
        for t in list_turns(db, session.id)
        if t.speaker == "learner" and t.kind == "practice"
    }
    now = datetime.now(UTC)
    saved = []
    for (c, norm), key in zip(items, audio_keys, strict=True):
        m = existing.get(norm)
        if m is None:
            turn = learner_turns.get(c.turn_index)
            m = Mistake(
                user_id=session.user_id,
                session_id=session.id,
                turn_id=turn.id if turn else None,
                language=session.language,
                original=c.original,
                corrected=c.corrected.strip(),
                normalized=norm,
                explanation=c.reason,
                category=c.category,
                source="auto",
                audio_key=key,
                **new_review_state(now),
            )
            db.add(m)
        else:
            if m.status == "mastered":
                for k, v in new_review_state(now).items():
                    setattr(m, k, v)
            if m.audio_key is None and key:
                m.audio_key = key
        saved.append(m)
    db.flush()
    return saved


def compute_scores(turns: list[Turn], feedback: Feedback | None) -> dict:
    scored = [
        t.pronunciation
        for t in turns
        if t.speaker == "learner" and t.kind == "practice" and t.pronunciation
    ]

    def avg(field: str) -> float | None:
        return round(sum(p[field] for p in scored) / len(scored), 1) if scored else None

    return {
        "fluency": avg("fluency"),
        "pronunciation": avg("accuracy"),
        "new_words": len(feedback.new_words) if feedback else 0,
    }


def _generate(db: Session, session: PracticeSession, p: Providers, state: dict) -> None:
    """Do the work and stage it on `session`.

    `state` is filled as we go so the caller can clean up after a mid-way failure:
    state["written"] = storage keys put so far, state["cost"] = USD spent so far.
    """
    turns = list_turns(db, session.id)
    practice = [t for t in turns if t.speaker == "learner" and t.kind == "practice"]
    if not practice:
        session.scores = compute_scores(turns, None)
        session.feedback = {"corrections": [], "new_words": []}
        session.status = "feedback_ready"
        return

    result = p.llm.feedback(build_context(session, turns))
    state["cost"] = result.cost_usd
    fb = result.value
    new_words = fb.new_words[:MAX_NEW_WORDS]
    fb = Feedback(corrections=fb.corrections, new_words=new_words)
    items = _clean(fb.corrections)[:MAX_CORRECTIONS]
    existing = _existing(db, session, [n for _, n in items])
    keys: list[str | None] = []
    written = state["written"]
    for n, (c, norm) in enumerate(items):
        old = existing.get(norm)
        if old is not None and old.audio_key:
            keys.append(None)  # the notebook entry already has its audio
            continue
        text = c.corrected.strip()
        mp3 = p.synthesizer.synthesize(text, LOCALES[session.language])
        key = f"sessions/{session.id}/fix-{n}.mp3"
        p.storage.put(key, mp3, "audio/mpeg")
        written.append(key)
        state["cost"] += tts_cost(len(text), p.settings)
        keys.append(key)
    mistakes = save_corrections(db, session, [c for c, _ in items], keys)
    session.feedback = {
        "corrections": [
            {
                "mistake_id": str(m.id),
                "original": c.original,
                "corrected": m.corrected,
                "reason": c.reason,
                "category": c.category,
                "audio_key": m.audio_key,
            }
            for (c, _), m in zip(items, mistakes, strict=True)
        ],
        "new_words": fb.new_words,
    }
    session.scores = compute_scores(turns, fb)
    add_cost(session, state["cost"], p.settings)
    session.status = "feedback_ready"


def generate_feedback(db: Session, session: PracticeSession, p: Providers) -> None:
    """Single transaction: any failure rolls everything back and marks the session failed."""
    session = lock_session(db, session.id)
    if session.status not in ("ended", "feedback_failed"):
        return  # already done (or never ended): nothing to generate
    sid = session.id
    state: dict = {"written": [], "cost": 0.0}
    try:
        _generate(db, session, p, state)
        db.commit()
    except Exception:
        log.warning(
            "feedback generation failed for session %s (LLM+TTS cost not saved: %.5f USD)",
            sid,
            state["cost"],
            exc_info=True,
        )
        db.rollback()
        if state["written"]:
            try:
                p.storage.delete(state["written"])
            except Exception:
                log.warning("could not clean up fix audio for session %s", sid, exc_info=True)
        failed = lock_session(db, sid)
        failed.status = "feedback_failed"
        db.commit()


def end_session(db: Session, session: PracticeSession, p: Providers) -> PracticeSession:
    session = lock_session(db, session.id)
    if session.status == "active":
        now = datetime.now(UTC)
        session.ended_at = now
        session.duration_s = int((now - session.started_at).total_seconds())
        session.status = "ended"
        db.commit()
    if session.status == "ended":  # also finishes a feedback run that never completed
        generate_feedback(db, session, p)
    else:
        db.rollback()  # release the row lock
    return session
