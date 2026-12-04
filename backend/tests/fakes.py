from coach.speech.types import Transcript


class FakeTranscriber:
    def __init__(self, texts: list[str]):
        self.texts = list(texts)
        self.calls: list[dict] = []

    def transcribe(self, wav16k: bytes, locale: str, reference_text: str | None = None):
        self.calls.append({"wav": wav16k, "locale": locale, "reference_text": reference_text})
        return Transcript(text=self.texts.pop(0), audio_seconds=1.0, pronunciation=None)


class FakeSynthesizer:
    def __init__(self):
        self.calls: list[dict] = []

    def synthesize(self, text: str, locale: str, slow: bool = False) -> bytes:
        self.calls.append({"text": text, "locale": locale, "slow": slow})
        return b"mp3:" + text.encode()


class MemoryStorage:
    def __init__(self):
        self.objects: dict[str, tuple[bytes, str]] = {}

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = (data, content_type)

    def url(self, key: str, expires_s: int = 3600) -> str:
        return f"mem://{key}"

    def delete(self, keys: list[str]) -> None:
        for k in keys:
            self.objects.pop(k, None)
