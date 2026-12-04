import io
import subprocess
import tempfile
import wave
from pathlib import Path

import imageio_ffmpeg


class AudioError(Exception):
    pass


def to_wav16k(data: bytes) -> bytes:
    """Decode any audio container to 16 kHz mono PCM WAV.

    Temp files are used (not pipes): m4a needs seekable input, and ffmpeg only
    writes a correct WAV header to a seekable output.
    """
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp, "in"), Path(tmp, "out.wav")
        src.write_bytes(data)
        cmd = [
            imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error",
            "-i", str(src), "-ac", "1", "-ar", "16000", "-f", "wav", str(dst),
        ]  # fmt: skip
        try:
            proc = subprocess.run(cmd, check=False, capture_output=True, timeout=60)
        except subprocess.TimeoutExpired as e:
            raise AudioError("audio conversion timed out") from e
        if proc.returncode != 0 or not dst.exists():
            raise AudioError(proc.stderr.decode(errors="replace").strip() or "undecodable audio")
        return dst.read_bytes()


def wav_seconds(wav: bytes) -> float:
    try:
        with wave.open(io.BytesIO(wav)) as w:
            return w.getnframes() / w.getframerate()
    except (wave.Error, EOFError) as e:
        raise AudioError("invalid wav") from e
