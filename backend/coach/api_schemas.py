import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from coach.models import PracticeSession, Turn
from coach.storage import Storage


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    interface_language: str
    level_fr: str
    level_en: str
    recording_consent_at: datetime | None


class Pronunciation(BaseModel):
    accuracy: float
    fluency: float


class TurnOut(BaseModel):
    id: uuid.UUID
    idx: int
    speaker: str
    kind: str
    text: str
    audio_url: str | None
    phrase_to_try: str | None = None
    invite: str | None = None
    pronunciation: Pronunciation | None = None


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    scenario_id: str
    language: str
    status: str
    started_at: datetime
    ended_at: datetime | None
    scores: dict | None
    ai_cost_usd: float


class ScenarioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    language: str
    title: str
    goal: str


class ScenarioList(BaseModel):
    items: list[ScenarioOut]


class SessionStartOut(BaseModel):
    session: SessionOut
    turns: list[TurnOut]


class TurnPairOut(BaseModel):
    learner: TurnOut
    coach: TurnOut
    scenario_complete: bool


class HelpOut(BaseModel):
    question: TurnOut
    answer: TurnOut


class HintOut(BaseModel):
    hint: str
    gloss: str


class RepeatOut(BaseModel):
    audio_url: str


def turn_out(turn: Turn, storage: Storage) -> TurnOut:
    extra = turn.extra or {}
    return TurnOut(
        id=turn.id,
        idx=turn.idx,
        speaker=turn.speaker,
        kind=turn.kind,
        text=turn.text,
        audio_url=storage.url(turn.audio_key) if turn.audio_key else None,
        phrase_to_try=extra.get("phrase_to_try"),
        invite=extra.get("invite"),
        pronunciation=turn.pronunciation,
    )


def session_out(session: PracticeSession) -> SessionOut:
    return SessionOut.model_validate(session)


class CorrectionOut(BaseModel):
    mistake_id: uuid.UUID
    original: str | None
    corrected: str
    reason: str | None
    category: str
    audio_url: str | None


class FeedbackOut(BaseModel):
    status: str
    scores: dict | None
    corrections: list[CorrectionOut]
    new_words: list[str]


def feedback_out(session: PracticeSession, storage: Storage) -> FeedbackOut:
    data = session.feedback or {}
    return FeedbackOut(
        status=session.status,
        scores=session.scores,
        corrections=[
            CorrectionOut(
                mistake_id=c["mistake_id"],
                original=c.get("original"),
                corrected=c["corrected"],
                reason=c.get("reason"),
                category=c["category"],
                audio_url=storage.url(c["audio_key"]) if c.get("audio_key") else None,
            )
            for c in data.get("corrections", [])
        ],
        new_words=data.get("new_words", []),
    )
