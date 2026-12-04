from dataclasses import dataclass, field


@dataclass
class TurnView:
    idx: int
    speaker: str  # "learner" | "coach"
    kind: str  # "practice" | "help" | "coach"
    text: str


@dataclass
class ConversationContext:
    language: str
    level: str
    scenario_title: str
    scenario_goal: str
    coach_instructions: str
    turns: list[TurnView] = field(default_factory=list)
