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


def make_wav(seconds: float) -> bytes:
    n = int(32000 * seconds)
    return (
        b"RIFF"
        + struct.pack("<I", 36 + n)
        + b"WAVEfmt "
        + struct.pack("<IHHIIHH", 16, 1, 1, 16000, 32000, 2, 16)
        + b"data"
        + struct.pack("<I", n)
        + b"\0" * n
    )


@respx.mock
def test_azure_transcriber_parses_detailed_result():
    route = respx.post(STT_URL).respond(
        json={
            "RecognitionStatus": "Success",
            "Duration": 5_000_000,
            "NBest": [
                {
                    "Display": "Bonjour, je voudrais un café.",
                    "AccuracyScore": 82,
                    "FluencyScore": 70,
                }
            ],
        }
    )
    t = AzureTranscriber(make_settings()).transcribe(make_wav(2.0), "fr-FR", "bonjour")
    assert t.audio_seconds == pytest.approx(2.0)  # clip length, not the response Duration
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
    t = AzureTranscriber(make_settings()).transcribe(make_wav(1.0), "fr-FR")
    assert t.text == "" and t.pronunciation is None


@respx.mock
def test_azure_transcriber_without_scores_has_no_pronunciation():
    respx.post(STT_URL).respond(
        json={"RecognitionStatus": "Success", "NBest": [{"Display": "Salut."}]}
    )
    t = AzureTranscriber(make_settings()).transcribe(make_wav(1.0), "fr-FR")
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
    wav = make_wav(1.0)
    t = OpenAITranscriber(make_settings(), client=client).transcribe(wav, "en-US")
    assert t.text == "hello there" and t.pronunciation is None
    assert t.audio_seconds == pytest.approx(1.0)
    assert calls[0]["model"] == "gpt-4o-transcribe"
    assert calls[0]["language"] == "en"
    assert "Keep grammar mistakes" in calls[0]["prompt"]


def _s3_with_head_error(code: str):
    from botocore.exceptions import ClientError

    calls = []

    class Client:
        def head_bucket(self, **kw):
            raise ClientError({"Error": {"Code": code}}, "HeadBucket")

        def create_bucket(self, **kw):
            calls.append(kw)

    storage = S3Storage(make_settings())
    storage._client = Client()
    return storage, calls


def test_ensure_bucket_creates_only_when_missing():
    storage, calls = _s3_with_head_error("404")
    storage.ensure_bucket()
    assert calls == [{"Bucket": "coach-test"}]


def test_ensure_bucket_reraises_other_errors():
    from botocore.exceptions import ClientError

    storage, calls = _s3_with_head_error("403")
    with pytest.raises(ClientError):
        storage.ensure_bucket()
    assert calls == []


@pytest.mark.integration
def test_s3_storage_roundtrip():
    storage = S3Storage(make_settings())
    storage.ensure_bucket()
    key = f"test/{uuid.uuid4()}.bin"
    storage.put(key, b"hello", "application/octet-stream")
    assert httpx.get(storage.url(key)).content == b"hello"
    storage.delete([key])
    assert httpx.get(storage.url(key)).status_code == 404


@pytest.mark.integration
def test_s3_delete_prefix_roundtrip():
    storage = S3Storage(make_settings())
    storage.ensure_bucket()
    prefix = f"test/{uuid.uuid4()}/"
    for i in range(3):
        storage.put(f"{prefix}{i}.bin", b"x", "application/octet-stream")
    keep = f"test/{uuid.uuid4()}/keep.bin"
    storage.put(keep, b"y", "application/octet-stream")
    assert storage.delete_prefix(prefix) == 3
    assert httpx.get(storage.url(f"{prefix}0.bin")).status_code == 404
    assert httpx.get(storage.url(keep)).content == b"y"
    assert storage.delete_prefix(prefix) == 0
    storage.delete([keep])
