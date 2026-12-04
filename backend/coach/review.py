import math
import re
import unicodedata
from datetime import datetime, timedelta

from rapidfuzz import fuzz

from coach.models import Mistake

INTERVALS_DAYS = (1, 3, 7)  # first review 1 day after creation; then 3, then 7
MASTERY_STREAK = 3  # 3 correct in a row -> mastered
MATCH_THRESHOLD = 85  # rapidfuzz fuzz.ratio on normalized text
SECONDS_PER_REVIEW = 20

_PUNCT = re.compile(r"[^\w\s'-]")


def normalize(text: str) -> str:
    """Canonical form for comparing phrases.

    NFC, drop every combining mark (Arabic tashkeel; precomposed French accents survive NFC),
    lowercase, curly apostrophe to straight, strip punctuation except ' and -, collapse spaces.
    """
    text = unicodedata.normalize("NFC", text)
    text = "".join(c for c in text if not unicodedata.category(c).startswith("M"))
    text = text.lower().replace("’", "'")
    text = _PUNCT.sub(" ", text.replace("_", " "))
    return " ".join(text.split())


def new_review_state(now: datetime) -> dict:
    return {"status": "to_review", "correct_streak": 0, "due_at": now + timedelta(days=1)}


def apply_review(m: Mistake, correct: bool, now: datetime) -> None:
    m.last_reviewed_at = now
    if not correct:
        m.correct_streak = 0
        m.due_at = now + timedelta(days=1)
        return
    m.correct_streak += 1
    if m.correct_streak >= MASTERY_STREAK:
        m.status = "mastered"
        m.due_at = None
    else:
        m.due_at = now + timedelta(days=INTERVALS_DAYS[m.correct_streak])


def speech_matches(said: str, target: str) -> bool:
    a, b = normalize(said), normalize(target)
    return bool(a and b) and fuzz.ratio(a, b) >= MATCH_THRESHOLD


def estimate_minutes(n: int) -> int:
    return math.ceil(n * SECONDS_PER_REVIEW / 60) if n > 0 else 0
