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
    """Parse the examples file; a malformed file raises ValueError naming the item and key."""
    path = path or DEFAULT_PATH
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    except yaml.YAMLError as e:
        raise ValueError(f"{path.name}: invalid YAML ({e})") from e
    if not isinstance(raw, list):
        raise ValueError(f"{path.name}: expected a YAML list of examples")  # noqa: TRY004
    examples = []
    for n, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"{path.name}: item {n} is not a mapping")  # noqa: TRY004
        missing = [k for k in ("question", "answer", "phrase_to_try") if k not in item]
        if missing:
            raise ValueError(f"{path.name}: item {n} is missing {', '.join(missing)}")
        examples.append(
            HassaniyaExample(
                question=item["question"],
                answer=item["answer"],
                phrase_to_try=item["phrase_to_try"],
                reviewed=bool(item.get("reviewed", False)),
            )
        )
    return examples


def check_examples(examples: list[HassaniyaExample]) -> None:
    """Startup warnings: unreviewed examples must not ship, and help needs reviewed ones."""
    unreviewed = sum(1 for e in examples if not e.reviewed)
    if unreviewed:
        log.warning(
            "%d unreviewed Hassaniya example(s) loaded; do not ship to real users", unreviewed
        )
    if unreviewed == len(examples):
        log.warning("no reviewed Hassaniya examples: help explanations are unguided")
