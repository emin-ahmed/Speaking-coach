from pathlib import Path

import pytest

from coach.speech.audio import AudioError, to_wav16k, wav_seconds

FIX = Path(__file__).parent / "fixtures"


def test_to_wav16k_converts_m4a():
    wav = to_wav16k((FIX / "hello_fr.m4a").read_bytes())
    assert wav.startswith(b"RIFF")
    assert wav_seconds(wav) == pytest.approx(2.0, abs=0.1)


def test_to_wav16k_rejects_garbage():
    with pytest.raises(AudioError):
        to_wav16k(b"not audio")
