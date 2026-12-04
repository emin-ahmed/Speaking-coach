import io

from openai import OpenAI

from coach.config import Settings
from coach.speech.audio import wav_seconds
from coach.speech.types import Transcript

PROMPT = "Transcribe verbatim. Keep grammar mistakes, hesitations and repetitions."


class OpenAITranscriber:
    def __init__(self, settings: Settings, client=None):
        self.model = settings.openai_transcribe_model
        self.client = client or OpenAI(api_key=settings.openai_api_key)

    def transcribe(
        self, wav16k: bytes, locale: str, reference_text: str | None = None
    ) -> Transcript:
        buf = io.BytesIO(wav16k)
        buf.name = "audio.wav"
        res = self.client.audio.transcriptions.create(
            model=self.model, file=buf, language=locale[:2], prompt=PROMPT
        )
        return Transcript(
            text=res.text.strip(), audio_seconds=wav_seconds(wav16k), pronunciation=None
        )
