import base64
import json
from xml.sax.saxutils import escape

import httpx

from coach.config import Settings
from coach.speech.audio import wav_seconds
from coach.speech.types import PronunciationScores, Transcript

TIMEOUT = 15.0
NO_SPEECH = {"NoMatch", "InitialSilenceTimeout"}


class AzureTranscriber:
    def __init__(self, settings: Settings):
        self.key = settings.azure_speech_key
        self.url = (
            f"https://{settings.azure_speech_region}.stt.speech.microsoft.com"
            "/speech/recognition/conversation/cognitiveservices/v1"
        )

    def transcribe(
        self, wav16k: bytes, locale: str, reference_text: str | None = None
    ) -> Transcript:
        assessment = {
            "ReferenceText": reference_text or "",
            "GradingSystem": "HundredMark",
            "Granularity": "Word",
        }
        headers = {
            "Ocp-Apim-Subscription-Key": self.key,
            "Content-Type": "audio/wav; codecs=audio/pcm; samplerate=16000",
            "Accept": "application/json",
            "Pronunciation-Assessment": base64.b64encode(json.dumps(assessment).encode()).decode(),
        }
        r = httpx.post(
            self.url,
            params={"language": locale, "format": "detailed"},
            headers=headers,
            content=wav16k,
            timeout=TIMEOUT,
        )
        r.raise_for_status()
        data = r.json()
        seconds = wav_seconds(wav16k)  # clip length (what STT bills), not recognized speech
        if data.get("RecognitionStatus") in NO_SPEECH or not data.get("NBest"):
            return Transcript(text="", audio_seconds=seconds, pronunciation=None)
        best = data["NBest"][0]
        scores = None
        if "AccuracyScore" in best and "FluencyScore" in best:
            scores = PronunciationScores(best["AccuracyScore"], best["FluencyScore"])
        return Transcript(text=best.get("Display", ""), audio_seconds=seconds, pronunciation=scores)


class AzureSynthesizer:
    OUTPUT_FORMAT = "audio-24khz-48kbitrate-mono-mp3"

    def __init__(self, settings: Settings):
        self.key = settings.azure_speech_key
        self.url = (
            f"https://{settings.azure_speech_region}.tts.speech.microsoft.com/cognitiveservices/v1"
        )
        self.voices = {"fr-FR": settings.azure_voice_fr, "en-US": settings.azure_voice_en}

    def synthesize(self, text: str, locale: str, slow: bool = False) -> bytes:
        body = escape(text)
        if slow:
            body = f'<prosody rate="-25%">{body}</prosody>'
        voice = self.voices[locale]
        ssml = (
            f"<speak version='1.0' xml:lang='{locale}'><voice name='{voice}'>{body}</voice></speak>"
        )
        r = httpx.post(
            self.url,
            headers={
                "Ocp-Apim-Subscription-Key": self.key,
                "Content-Type": "application/ssml+xml",
                "X-Microsoft-OutputFormat": self.OUTPUT_FORMAT,
            },
            content=ssml.encode(),
            timeout=TIMEOUT,
        )
        r.raise_for_status()
        return r.content
