import logging
from datetime import datetime
from decimal import Decimal

from coach.config import Settings
from coach.errors import AppError

log = logging.getLogger("coach.costs")

# USD per 1M tokens (Haiku rate for prompts <= 100K); cache write = 1.25 x input.
# claude-sonnet-5 is what a refusal fallback may bill.
MODEL_PRICES = {
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50, "cache_read": 0.01},  # verify in Task 4
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00, "cache_read": 0.10},
    "claude-sonnet-5": {"input": 2.00, "output": 10.00, "cache_read": 0.20},  # verify in Task 4
}


def validate_models(s: Settings) -> None:
    """Fail at startup, not after a paid call, when a configured model has no price."""
    for field in ("coach_model", "tutor_model"):
        model = getattr(s, field)
        if model not in MODEL_PRICES:
            raise ValueError(
                f"{field.upper()}={model!r} has no entry in MODEL_PRICES "
                f"(known: {', '.join(MODEL_PRICES)}); add its price in coach/costs.py"
            )


def llm_cost(model: str, usage) -> float:
    price = MODEL_PRICES[model]  # KeyError on unknown model, on purpose
    cache_read = getattr(usage, "cache_read_input_tokens", None) or 0
    cache_write = getattr(usage, "cache_creation_input_tokens", None) or 0
    return (
        (usage.input_tokens or 0) * price["input"]
        + (usage.output_tokens or 0) * price["output"]
        + cache_read * price["cache_read"]
        + cache_write * price["input"] * 1.25
    ) / 1_000_000


def stt_cost(seconds: float, s: Settings) -> float:
    return seconds / 60 * s.stt_usd_per_minute


def tts_cost(chars: int, s: Settings) -> float:
    return chars / 1_000_000 * s.tts_usd_per_million_chars


class SessionLimitReached(AppError):
    def __init__(self, reason: str):  # "cost" | "duration" | "turns"
        super().__init__(409, "session_limit", reason)


def check_limits(session, learner_turns: int, now: datetime, s: Settings) -> None:
    if Decimal(str(session.ai_cost_usd)) >= Decimal(str(s.session_cost_cap_usd)):
        raise SessionLimitReached("cost")
    if (now - session.started_at).total_seconds() >= s.session_max_seconds:
        raise SessionLimitReached("duration")
    if learner_turns >= s.session_max_learner_turns:
        raise SessionLimitReached("turns")


def add_cost(session, usd: float, s: Settings) -> None:
    session.ai_cost_usd = Decimal(str(session.ai_cost_usd)) + Decimal(str(round(usd, 6)))
    cap = Decimal(str(s.session_cost_cap_usd))
    if not session.cost_warned and session.ai_cost_usd >= cap * Decimal("0.8"):
        session.cost_warned = True
        log.warning(
            "session %s reached %.0f%% of the cost cap (%s of %s USD)",
            session.id,
            100 * session.ai_cost_usd / cap,
            session.ai_cost_usd,
            cap,
        )
