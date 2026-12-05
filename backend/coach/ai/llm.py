from dataclasses import dataclass
from typing import Protocol, TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

from coach.ai import prompts
from coach.ai.context import ConversationContext
from coach.ai.hassaniya import HassaniyaExample
from coach.ai.schemas import CoachReply, Feedback, HelpReply, Hint, PhraseGloss
from coach.config import Settings
from coach.costs import MODEL_PRICES, llm_cost

T = TypeVar("T")
HELP_PREFIX = "[Question d'aide en hassaniya/arabe]"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_ITEMS = 5
DEFAULT_TIMEOUT_S = 20.0  # per call; the provider call runs while the session row is locked
FEEDBACK_TIMEOUT_S = 60.0


@dataclass
class LLMResult[T]:
    value: T
    cost_usd: float


class LLMError(Exception):
    """Any model failure: refusal, truncated or empty output."""


class LLMRefusal(LLMError):
    pass


class LLM(Protocol):
    def coach_reply(self, ctx: ConversationContext) -> LLMResult[CoachReply]: ...
    def help_reply(self, ctx: ConversationContext, question: str) -> LLMResult[HelpReply]: ...
    def hint(self, ctx: ConversationContext) -> LLMResult[Hint]: ...
    def feedback(self, ctx: ConversationContext) -> LLMResult[Feedback]: ...
    def gloss(self, phrase: str, language: str) -> LLMResult[PhraseGloss]: ...


def _fallback_kwargs(model: str) -> dict:
    """Server-side refusal fallback exists on Sonnet models only (not Haiku 5.5)."""
    if "sonnet" in model:
        return {"betas": [FALLBACK_BETA], "fallbacks": "default"}
    return {}


def history_messages(ctx: ConversationContext) -> list[dict]:
    """Turns as strictly alternating user/assistant messages, starting with a user message."""
    msgs: list[dict] = []
    for t in ctx.turns:
        role = "user" if t.speaker == "learner" else "assistant"
        text = f"{HELP_PREFIX} {t.text}" if (t.kind == "help" and role == "user") else t.text
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"] += "\n" + text
        else:
            msgs.append({"role": role, "content": text})
    if not msgs or msgs[0]["role"] == "assistant":
        msgs.insert(0, {"role": "user", "content": "[Début de la conversation]"})
    return msgs


def transcript_text(ctx: ConversationContext) -> str:
    lines = []
    for t in ctx.turns:
        tag = f" ({t.kind})" if t.kind == "help" else ""
        lines.append(f"[idx {t.idx}] {t.speaker}{tag}: {t.text}")
    return "\n".join(lines)


_CLIENT_OPTS = {"timeout": anthropic.Timeout(DEFAULT_TIMEOUT_S, connect=5.0), "max_retries": 1}


class ClaudeLLM:
    def __init__(
        self,
        settings: Settings,
        client: anthropic.Anthropic | None = None,
        examples: list[HassaniyaExample] | None = None,
    ):
        self.settings = settings
        self.examples = examples or []  # loaded once at startup (main.py lifespan)
        self._client = client

    @property
    def client(self) -> anthropic.Anthropic:
        # Lazy: credentials resolve only when first needed. A key in Settings (backend/.env) wins;
        # otherwise the SDK finds its own (environment variable or `ant auth login`).
        if self._client is None:
            key = self.settings.anthropic_api_key
            self._client = (
                anthropic.Anthropic(api_key=key, **_CLIENT_OPTS)
                if key
                else anthropic.Anthropic(**_CLIENT_OPTS)
            )
        return self._client

    def _call(
        self,
        model: str,
        schema: type[BaseModel],
        system: str,
        messages: list[dict],
        effort: str,
        max_tokens: int = 4000,
        timeout: float = DEFAULT_TIMEOUT_S,
    ) -> tuple[BaseModel, float]:
        # messages.create + our own validation (not messages.parse): parse() validates the JSON
        # inside the call, so a truncated or refused response would raise a bare pydantic
        # ValidationError (whose message quotes the model text) before stop_reason is readable.
        response = self.client.beta.messages.create(
            model=model,
            max_tokens=max_tokens,
            output_config={
                "effort": effort,
                "format": {"type": "json_schema", "schema": anthropic.transform_schema(schema)},
            },
            system=system,
            messages=messages,
            cache_control={"type": "ephemeral"},
            timeout=timeout,
            **_fallback_kwargs(model),
        )
        if response.stop_reason == "refusal":
            raise LLMRefusal(f"{model} refused the request")
        if response.stop_reason == "max_tokens":
            raise LLMError(f"{model} output truncated (max_tokens)")
        text = "".join(b.text for b in response.content if b.type == "text")
        try:
            parsed = schema.model_validate_json(text)
        except ValidationError as e:
            # Never chain or log the error: its input_value is model output (learner phrases).
            raise LLMError(
                f"{model} returned invalid output ({e.error_count()} error(s))"
            ) from None
        billed = response.model if response.model in MODEL_PRICES else model
        return parsed, llm_cost(billed, response.usage)

    def coach_reply(self, ctx: ConversationContext) -> LLMResult[CoachReply]:
        value, cost = self._call(
            self.settings.coach_model,
            CoachReply,
            prompts.coach_prompt(ctx),
            history_messages(ctx),
            "low",
        )
        return LLMResult(value, cost)

    def help_reply(self, ctx: ConversationContext, question: str) -> LLMResult[HelpReply]:
        messages = history_messages(ctx)
        text = f"{HELP_PREFIX} {question}"
        if messages[-1]["role"] == "user":
            messages[-1]["content"] += "\n" + text
        else:
            messages.append({"role": "user", "content": text})
        value, cost = self._call(
            self.settings.tutor_model,
            HelpReply,
            prompts.help_prompt(ctx, self.examples),
            messages,
            "low",
        )
        return LLMResult(value, cost)

    def hint(self, ctx: ConversationContext) -> LLMResult[Hint]:
        value, cost = self._call(
            self.settings.coach_model,
            Hint,
            prompts.hint_prompt(ctx),
            [{"role": "user", "content": transcript_text(ctx)}],
            "low",
        )
        return LLMResult(value, cost)

    def feedback(self, ctx: ConversationContext) -> LLMResult[Feedback]:
        value, cost = self._call(
            self.settings.tutor_model,
            Feedback,
            prompts.feedback_prompt(ctx),
            [{"role": "user", "content": transcript_text(ctx)}],
            "medium",
            max_tokens=16000,
            timeout=FEEDBACK_TIMEOUT_S,
        )
        value.corrections = value.corrections[:MAX_ITEMS]
        value.new_words = value.new_words[:MAX_ITEMS]
        return LLMResult(value, cost)

    def gloss(self, phrase: str, language: str) -> LLMResult[PhraseGloss]:
        value, cost = self._call(
            self.settings.coach_model,
            PhraseGloss,
            prompts.gloss_prompt(language),
            [{"role": "user", "content": phrase}],
            "low",
        )
        return LLMResult(value, cost)
