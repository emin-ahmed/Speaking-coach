from typing import Literal

from pydantic import BaseModel


class CoachReply(BaseModel):
    reply: str
    scenario_complete: bool


class HelpReply(BaseModel):
    explanation: str
    phrase_to_try: str
    invite: str


class Hint(BaseModel):
    hint: str
    gloss: str


class Correction(BaseModel):
    turn_index: int
    original: str
    corrected: str
    reason: str
    category: Literal["grammar", "vocabulary", "pronunciation", "register", "other"]


class Feedback(BaseModel):
    corrections: list[Correction]
    new_words: list[str]


class PhraseGloss(BaseModel):
    gloss: str
