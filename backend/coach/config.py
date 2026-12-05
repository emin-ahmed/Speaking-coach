from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    jwt_secret: str
    dev_auth: bool = False

    s3_endpoint: str
    s3_public_endpoint: str
    s3_bucket: str
    s3_key: str
    s3_secret: str

    azure_speech_key: str
    azure_speech_region: str
    openai_api_key: str | None = None
    # Optional: when unset, the Anthropic SDK uses its own credentials (ANTHROPIC_API_KEY in the
    # process environment, or `ant auth login`). pydantic-settings does not export .env to os.environ.
    anthropic_api_key: str | None = None
    openai_transcribe_model: str = "gpt-4o-transcribe"
    azure_voice_fr: str = "fr-FR-DeniseNeural"
    azure_voice_en: str = "en-US-JennyNeural"
    transcriber: Literal["azure", "openai"] = "azure"
    help_speech_locale: str = "ar-SA"

    coach_model: str = "claude-haiku-5-5"
    tutor_model: str = "claude-sonnet-5-5"

    # Required on purpose: 0 would silently disable the cost cap.
    stt_usd_per_minute: float
    tts_usd_per_million_chars: float

    session_max_seconds: int = 600
    session_max_learner_turns: int = 40
    session_cost_cap_usd: float = 0.30

    s3_ensure_bucket: bool = True
