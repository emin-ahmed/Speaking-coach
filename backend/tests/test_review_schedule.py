from datetime import UTC, datetime, timedelta

from coach.models import Mistake
from coach.review import (
    INTERVALS_DAYS,
    MASTERY_STREAK,
    MATCH_THRESHOLD,
    apply_review,
    estimate_minutes,
    new_review_state,
    normalize,
    speech_matches,
)

NOW = datetime(2026, 12, 4, 10, 0, tzinfo=UTC)


def fresh() -> Mistake:
    return Mistake(**new_review_state(NOW))


def test_constants():
    assert INTERVALS_DAYS == (1, 3, 7) and MASTERY_STREAK == 3 and MATCH_THRESHOLD == 85


def test_schedule_sequence_to_mastery():
    m = fresh()
    assert m.due_at == NOW + timedelta(days=1)
    t = NOW + timedelta(days=1)
    apply_review(m, True, t)
    assert (m.status, m.correct_streak, m.due_at) == ("to_review", 1, t + timedelta(days=3))
    assert m.last_reviewed_at == t
    t2 = t + timedelta(days=3)
    apply_review(m, True, t2)
    assert (m.correct_streak, m.due_at) == (2, t2 + timedelta(days=7))
    t3 = t2 + timedelta(days=7)
    apply_review(m, True, t3)
    assert (m.status, m.correct_streak, m.due_at) == ("mastered", 3, None)
    assert m.last_reviewed_at == t3


def test_wrong_resets():
    m = fresh()
    apply_review(m, True, NOW)
    apply_review(m, True, NOW)
    apply_review(m, False, NOW)
    assert m.correct_streak == 0 and m.status == "to_review"
    assert m.due_at == NOW + timedelta(days=1) and m.last_reviewed_at == NOW


def test_normalize():
    assert normalize("Je voudrais  ouvrir un compte.") == "je voudrais ouvrir un compte"
    assert normalize("L’eau") == "l'eau"


def test_speech_matches_small_difference():
    target = "Je voudrais ouvrir un compte."
    assert speech_matches("je voudrais ouvrir une compte", target)
    assert speech_matches("Je voudrais ouvrir un compte", target)


def test_speech_rejects_different_phrase():
    assert not speech_matches("bonjour madame", "Je voudrais ouvrir un compte.")
    assert not speech_matches("", "Je voudrais ouvrir un compte.")


def test_estimate_minutes():
    assert estimate_minutes(9) == 3
    assert estimate_minutes(0) == 0
    assert estimate_minutes(1) == 1
    assert estimate_minutes(4) == 2
