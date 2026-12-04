from pathlib import Path

import yaml
from sqlalchemy.orm import Session

from coach.models import Scenario

SCENARIOS_DIR = Path(__file__).resolve().parent / "scenarios"
FIELDS = (
    "language",
    "title",
    "goal",
    "level_min",
    "level_max",
    "opening_line",
    "coach_instructions",
)


def seed_scenarios(db: Session, directory: Path | None = None) -> int:
    """Upsert every scenario YAML; returns how many files were processed."""
    paths = sorted((directory or SCENARIOS_DIR).glob("*.yaml"))
    for path in paths:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        scenario = db.get(Scenario, data["id"])
        if scenario is None:
            scenario = Scenario(id=data["id"])
            db.add(scenario)
        for field in FIELDS:
            setattr(scenario, field, data[field])
    db.commit()
    return len(paths)
