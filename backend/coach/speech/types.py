from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class PronunciationScores:
    accuracy: float  # 0-100
    fluency: float  # 0-100


@dataclass(frozen=True)
class Transcript:
    text: str
    audio_seconds: float
    pronunciation: PronunciationScores | None


class Transcriber(Protocol):
    def transcribe(
        self, wav16k: bytes, locale: str, reference_text: str | None = None
    ) -> Transcript: ...


class Synthesizer(Protocol):
    def synthesize(self, text: str, locale: str, slow: bool = False) -> bytes: ...  # mp3
