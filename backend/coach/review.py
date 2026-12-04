import re
import unicodedata
from datetime import datetime, timedelta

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
