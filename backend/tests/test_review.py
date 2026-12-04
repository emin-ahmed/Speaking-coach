from datetime import UTC, datetime, timedelta

from coach.review import new_review_state, normalize


def test_normalize_keeps_french_accents_and_lowercases():
    assert (
        normalize("  Je Voudrais   un CAFÉ, s'il vous plaît !  ")
        == "je voudrais un café s'il vous plaît"
    )


def test_normalize_decomposed_accents_match_precomposed():
    assert normalize("café") == normalize("café") == "café"  # NFC first


def test_normalize_removes_tashkeel_without_splitting_words():
    assert normalize("مَرْحَبًا بِكَ") == "مرحبا بك"


def test_normalize_handles_curly_apostrophe_and_hyphen():
    assert normalize("L’eau c’est peut-être bon.") == "l'eau c'est peut-être bon"


def test_normalize_strips_punctuation():
    assert normalize("«Bonjour», dit-il ; « ça va ? »") == "bonjour dit-il ça va"


def test_new_review_state():
    now = datetime(2026, 12, 4, tzinfo=UTC)
    assert new_review_state(now) == {
        "status": "to_review",
        "correct_streak": 0,
        "due_at": now + timedelta(days=1),
    }
