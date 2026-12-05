from dataclasses import dataclass

from fastapi import Depends, Request

from coach.ai.llm import LLM, ClaudeLLM
from coach.auth import get_settings
from coach.config import Settings
from coach.speech.azure import AzureSynthesizer, AzureTranscriber
from coach.speech.openai_stt import OpenAITranscriber
from coach.speech.types import Synthesizer, Transcriber
from coach.storage import S3Storage, Storage

LOCALES = {"fr": "fr-FR", "en": "en-US"}


@dataclass
class Providers:
    transcriber: Transcriber
    synthesizer: Synthesizer
    llm: LLM
    storage: Storage
    settings: Settings


def get_providers(request: Request, settings: Settings = Depends(get_settings)) -> Providers:
    cached = getattr(request.app.state, "providers", None)
    if cached is None:
        transcriber = (
            OpenAITranscriber(settings)
            if settings.transcriber == "openai"
            else AzureTranscriber(settings)
        )
        cached = Providers(
            transcriber=transcriber,
            synthesizer=AzureSynthesizer(settings),
            llm=ClaudeLLM(
                settings, examples=getattr(request.app.state, "hassaniya_examples", None)
            ),
            storage=S3Storage(settings),
            settings=settings,
        )
        request.app.state.providers = cached
    return cached
