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

    def delete_prefix(self, prefix: str) -> int:
        keys = [k for k in self.objects if k.startswith(prefix)]
        self.delete(keys)
        return len(keys)


class FakeLLM:
    """Configurable LLM stand-in; records (method, args) in `calls`."""

    def __init__(
        self, coach=None, help=None, hint=None, feedback=None, gloss=None, cost=0.001, raise_on=None
    ):
        from coach.ai.schemas import CoachReply, Feedback, HelpReply, Hint, PhraseGloss

        self.cost = cost
        self.raise_on: dict[str, Exception] = dict(raise_on or {})  # method name -> error
        self.values = {
            "coach_reply": coach or CoachReply(reply="Bonjour !", scenario_complete=False),
            "help_reply": help
            or HelpReply(explanation="شرح", phrase_to_try="Bonjour", invite="Dites : Bonjour"),
            "hint": hint or Hint(hint="Je voudrais", gloss="أريد"),
            "feedback": feedback or Feedback(corrections=[], new_words=[]),
            "gloss": gloss or PhraseGloss(gloss="مرحبا"),
        }
        self.calls: list[tuple] = []

    def _result(self, name, *args):
        from coach.ai.llm import LLMResult

        self.calls.append((name, *args))
        if name in self.raise_on:
            raise self.raise_on[name]
        value = self.values[name]
        if isinstance(value, Exception):
            raise value
        return LLMResult(value, self.cost)

    def coach_reply(self, ctx):
        return self._result("coach_reply", ctx)

    def help_reply(self, ctx, question):
        return self._result("help_reply", ctx, question)

    def hint(self, ctx):
        return self._result("hint", ctx)

    def feedback(self, ctx):
        return self._result("feedback", ctx)

    def gloss(self, phrase, language):
        return self._result("gloss", phrase, language)
