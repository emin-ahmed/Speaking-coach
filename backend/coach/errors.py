"""App errors rendered as {"error": code, "reason"?: str} by one FastAPI handler."""

import logging

import anthropic
import httpx
import openai
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

log = logging.getLogger("coach.errors")


class AppError(Exception):
    def __init__(self, status: int, code: str, reason: str | None = None):
        super().__init__(code if reason is None else f"{code}: {reason}")
        self.status = status
        self.code = code
        self.reason = reason


class NotFound(AppError):
    def __init__(self):
        super().__init__(404, "not_found")


class ConsentRequired(AppError):
    def __init__(self):
        super().__init__(403, "consent_required")


class SessionEnded(AppError):
    def __init__(self):
        super().__init__(409, "session_ended")


class SessionActive(AppError):
    def __init__(self):
        super().__init__(409, "session_active")


class FeedbackNotRetryable(AppError):
    def __init__(self):
        super().__init__(409, "feedback_not_retryable")


class TurnInProgress(AppError):
    def __init__(self):
        super().__init__(409, "turn_in_progress")


class AudioTooLong(AppError):
    def __init__(self):
        super().__init__(413, "audio_too_long")


class NoSpeech(AppError):
    def __init__(self):
        super().__init__(422, "no_speech")


class BadRequest(AppError):
    def __init__(self):
        super().__init__(422, "bad_request")


class NothingToRepeat(AppError):
    def __init__(self):
        super().__init__(404, "nothing_to_repeat")


def render(status: int, code: str, reason: str | None = None) -> JSONResponse:
    body: dict = {"error": code}
    if reason is not None:
        body["reason"] = reason
    return JSONResponse(body, status_code=status)


def register_error_handlers(app: FastAPI) -> None:
    # Imported here: coach.ai.llm imports coach.costs, which imports this module.
    from coach.ai.llm import LLMError, LLMRefusal

    provider_errors = (
        LLMError,
        httpx.HTTPError,
        anthropic.APIError,
        openai.APIError,
        ClientError,
        BotoCoreError,
    )

    @app.exception_handler(AppError)
    async def _app_error(_: Request, e: AppError):
        return render(e.status, e.code, e.reason)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, e: RequestValidationError):
        return render(422, "bad_request")

    @app.exception_handler(LLMRefusal)
    async def _refusal(_: Request, e: LLMRefusal):
        log.warning("coach refused: %s", e)
        return render(502, "coach_unavailable")

    async def _provider(_: Request, e: Exception):
        log.warning("provider error: %r", e)
        return render(503, "provider_unavailable")

    for exc in provider_errors:
        app.add_exception_handler(exc, _provider)
