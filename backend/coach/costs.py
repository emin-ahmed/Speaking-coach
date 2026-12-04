from coach.config import Settings

# USD per 1M tokens (Haiku rate for prompts <= 100K); cache write = 1.25 x input.
# claude-sonnet-5 is what a refusal fallback may bill.
MODEL_PRICES = {
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50, "cache_read": 0.01},  # verify in Task 4
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00, "cache_read": 0.10},
    "claude-sonnet-5": {"input": 2.00, "output": 10.00, "cache_read": 0.20},  # verify in Task 4
}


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
