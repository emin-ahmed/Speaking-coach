import logging
from dataclasses import dataclass
from pathlib import Path

import yaml

log = logging.getLogger(__name__)

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "content" / "hassaniya_examples.yaml"


@dataclass
class HassaniyaExample:
    question: str
    answer: str
    phrase_to_try: str
    reviewed: bool


def load_examples(path: Path | None = None) -> list[HassaniyaExample]:
    raw = yaml.safe_load((path or DEFAULT_PATH).read_text(encoding="utf-8")) or []
    examples = [
        HassaniyaExample(
            question=item["question"],
            answer=item["answer"],
            phrase_to_try=item["phrase_to_try"],
            reviewed=bool(item.get("reviewed", False)),
        )
        for item in raw
    ]
    unreviewed = sum(1 for e in examples if not e.reviewed)
    if unreviewed:
        log.warning(
            "%d unreviewed Hassaniya example(s) loaded; do not ship to real users", unreviewed
        )
    return examples
