import struct
import uuid
from types import SimpleNamespace

import httpx
import pytest
import respx

from coach.speech.azure import AzureSynthesizer, AzureTranscriber
from coach.speech.openai_stt import OpenAITranscriber
from coach.storage import S3Storage
from tests.conftest import make_settings

STT_URL = (
    "https://westeurope.stt.speech.microsoft.com"
    "/speech/recognition/conversation/cognitiveservices/v1"
)
TTS_URL = "https://westeurope.tts.speech.microsoft.com/cognitiveservices/v1"


@respx.mock
def test_azure_transcriber_parses_detailed_result():
    route = respx.post(STT_URL).respond(
        json={
            "RecognitionStatus": "Success",
            "Duration": 20_000_000,
            "NBest": [
                {
                    "Display": "Bonjour, je voudrais un café.",
                    "AccuracyScore": 82,
                    "FluencyScore": 70,
                }
            ],
        }
    )
    t = AzureTranscriber(make_settings()).transcribe(b"RIFFxxxx", "fr-FR", "bonjour")
    assert t.text == "Bonjour, je voudrais un café."
    assert t.pronunciation.accuracy == 82 and t.pronunciation.fluency == 70
    req = route.calls.last.request
    assert req.url.params["language"] == "fr-FR"
    assert req.url.params["format"] == "detailed"
    assert "Pronunciation-Assessment" in req.headers
    assert req.headers["Ocp-Apim-Subscription-Key"] == "test"


@respx.mock
def test_azure_transcriber_nomatch_returns_empty():
    respx.post(STT_URL).respond(json={"RecognitionStatus": "NoMatch"})
    t = AzureTranscriber(make_settings()).transcribe(b"RIFFxxxx", "fr-FR")
    assert t.text == "" and t.pronunciation is None


@respx.mock
def test_azure_transcriber_without_scores_has_no_pronunciation():
    respx.post(STT_URL).respond(
        json={"RecognitionStatus": "Success", "NBest": [{"Display": "Salut."}]}
    )
    t = AzureTranscriber(make_settings()).transcribe(b"RIFFxxxx", "fr-FR")
    assert t.text == "Salut." and t.pronunciation is None


@respx.mock
def test_azure_synthesizer_slow_uses_prosody():
    route = respx.post(TTS_URL).respond(content=b"mp3bytes")
    out = AzureSynthesizer(make_settings()).synthesize("Tom & Jerry <3", "fr-FR", slow=True)
    assert out == b"mp3bytes"
    req = route.calls.last.request
    body = req.content.decode()
    assert 'rate="-25%"' in body
    assert "Tom &amp; Jerry &lt;3" in body
    assert "fr-FR-DeniseNeural" in body
    assert req.headers["X-Microsoft-OutputFormat"] == "audio-24khz-48kbitrate-mono-mp3"


@respx.mock
def test_azure_synthesizer_normal_has_no_prosody():
    route = respx.post(TTS_URL).respond(content=b"x")
    AzureSynthesizer(make_settings()).synthesize("Hi", "en-US")
    body = route.calls.last.request.content.decode()
    assert "prosody" not in body and "en-US-JennyNeural" in body


@respx.mock
def test_azure_errors_raise():
    respx.post(TTS_URL).respond(status_code=500)
    with pytest.raises(httpx.HTTPStatusError):
        AzureSynthesizer(make_settings()).synthesize("Hi", "en-US")


def test_openai_transcriber_uses_stub_client():
    calls = []

    class Transcriptions:
        def create(self, **kw):
            calls.append(kw)
            return SimpleNamespace(text="hello there")

    client = SimpleNamespace(audio=SimpleNamespace(transcriptions=Transcriptions()))
    wav = (
        b"RIFF"
        + struct.pack("<I", 36 + 32000)
        + b"WAVEfmt "
        + struct.pack("<IHHIIHH", 16, 1, 1, 16000, 32000, 2, 16)
        + b"data"
        + struct.pack("<I", 32000)
        + b"\0" * 32000
    )
    t = OpenAITranscriber(make_settings(), client=client).transcribe(wav, "en-US")
    assert t.text == "hello there" and t.pronunciation is None
    assert t.audio_seconds == pytest.approx(1.0)
    assert calls[0]["model"] == "gpt-4o-transcribe"
    assert calls[0]["language"] == "en"
    assert "Keep grammar mistakes" in calls[0]["prompt"]


@pytest.mark.integration
def test_s3_storage_roundtrip():
    storage = S3Storage(make_settings())
    storage.ensure_bucket()
    key = f"test/{uuid.uuid4()}.bin"
    storage.put(key, b"hello", "application/octet-stream")
    assert httpx.get(storage.url(key)).content == b"hello"
    storage.delete([key])
    assert httpx.get(storage.url(key)).status_code == 404
