"""Speech and model bake-off tooling (owner-run, needs real API keys).

Speech mode:  uv run python scripts/speech_bakeoff.py --clips docs/bakeoff/clips.csv \
                  --audio-dir docs/bakeoff/audio
LLM mode:     uv run python scripts/speech_bakeoff.py --llm --questions Q.yaml --transcripts T.yaml

The pure logic (normalize, WER, CSV parsing, A/B shuffling, rendering) lives in plain
functions so tests can import it as `scripts.speech_bakeoff`.
"""

import argparse
import csv
import os
import random
import statistics
import sys
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

if __package__ in (None, ""):  # run as a script: make `coach` importable
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

CSV_HEADER = ["file", "locale", "verbatim_reference", "has_mistake"]
KEPT_MISTAKE_MAX_WER = 0.1
TIMING_RUNS = 5
MODELS = {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-5"}


class BakeoffError(Exception):
    """A user-facing problem (bad input, missing credentials)."""


# ---------------------------------------------------------------- pure logic


def normalize(text: str) -> str:
    """Lowercase, NFC, curly apostrophe to straight, drop punctuation except ' and -."""
    text = unicodedata.normalize("NFC", text).lower().replace("’", "'")
    # Drop combining marks (e.g. Arabic tashkeel) outright so vocalized words stay one token.
    text = "".join(ch for ch in text if not unicodedata.category(ch).startswith("M"))
    kept = [
        ch if (ch.isalnum() or ch in "'-" or ch.isspace()) else " "
        for ch in text
    ]  # fmt: skip
    return " ".join("".join(kept).split())


def wer(hypothesis: str, reference: str) -> float:
    import jiwer

    ref, hyp = normalize(reference), normalize(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    return float(jiwer.wer(ref, hyp))


def kept_mistake(wer_value: float) -> bool:
    """The transcriber preserved the learner's mistake if it stayed close to what was said."""
    return wer_value <= KEPT_MISTAKE_MAX_WER


@dataclass
class Clip:
    file: str
    locale: str
    verbatim_reference: str
    has_mistake: bool


def parse_clips(path: Path) -> list[Clip]:
    with open(path, newline="", encoding="utf-8") as f:
        lines = [ln for ln in f if ln.strip() and not ln.lstrip().startswith("#")]
    reader = csv.reader(lines)
    header = next(reader, None)
    if header is None or [h.strip() for h in header] != CSV_HEADER:
        raise BakeoffError(
            f"{path}: bad header {header!r}; expected columns exactly: {','.join(CSV_HEADER)}"
        )
    clips = []
    for n, row in enumerate(reader, start=2):
        if len(row) != 4:
            raise BakeoffError(f"{path}: row {n} has {len(row)} columns, expected 4")
        flag = row[3].strip().lower()
        if flag not in ("true", "false"):
            raise BakeoffError(f"{path}: row {n} has_mistake must be true or false, got {row[3]!r}")
        clips.append(Clip(row[0].strip(), row[1].strip(), row[2].strip(), flag == "true"))
    return clips


@dataclass
class SpeechRow:
    transcriber: str
    file: str
    locale: str
    reference: str
    hypothesis: str
    wer: float | None
    latency_ms: float
    kept_mistake: bool | None  # None when the clip has no deliberate mistake
    error: str | None = None


def run_speech(
    clips: list[Clip], transcribers: dict, load_wav: Callable[[Clip], bytes]
) -> list[SpeechRow]:
    rows = []
    for name, t in transcribers.items():
        for clip in clips:
            start = time.perf_counter()
            try:
                wav = load_wav(clip)
                start = time.perf_counter()
                text = t.transcribe(wav, clip.locale).text
            except Exception as e:  # noqa: BLE001  one failing clip must not abort the run
                ms = (time.perf_counter() - start) * 1000
                rows.append(
                    SpeechRow(name, clip.file, clip.locale, clip.verbatim_reference, "",
                              None, ms, None, error=str(e) or type(e).__name__)
                )  # fmt: skip
                continue
            ms = (time.perf_counter() - start) * 1000
            w = wer(text, clip.verbatim_reference)
            kept = kept_mistake(w) if clip.has_mistake else None
            rows.append(SpeechRow(name, clip.file, clip.locale, clip.verbatim_reference,
                                  text, w, ms, kept))  # fmt: skip
    return rows


def time_calls(fn: Callable[[], object], runs: int = TIMING_RUNS) -> list[float]:
    out = []
    for _ in range(runs):
        start = time.perf_counter()
        fn()
        out.append((time.perf_counter() - start) * 1000)
    return out


def _md_cell(s: str) -> str:
    return s.replace("|", "\\|").replace("\n", " ")


def render_speech_report(
    rows: list[SpeechRow], timings: dict[str, list[float] | str], timestamp: str
) -> str:
    out = [f"# Speech bake-off results\n\nGenerated {timestamp}\n"]
    names = list(dict.fromkeys(r.transcriber for r in rows))
    for name in names:
        out.append(f"## {name}\n")
        out.append("| file | locale | reference | output | WER | latency ms | kept mistake |")
        out.append("|---|---|---|---|---|---|---|")
        for r in (r for r in rows if r.transcriber == name):
            if r.error:
                out.append(f"| {r.file} | {r.locale} | {_md_cell(r.reference)} | "
                           f"ERROR: {_md_cell(r.error)} | - | {r.latency_ms:.0f} | - |")  # fmt: skip
                continue
            kept = "-" if r.kept_mistake is None else ("yes" if r.kept_mistake else "no")
            out.append(f"| {r.file} | {r.locale} | {_md_cell(r.reference)} | "
                       f"{_md_cell(r.hypothesis)} | {r.wer:.2f} | {r.latency_ms:.0f} | {kept} |")  # fmt: skip
        out.append("")
    out.append("## Summary\n")
    out.append(
        "| transcriber | locale | clips | mean WER | kept-mistake rate | median latency ms |"
    )
    out.append("|---|---|---|---|---|---|")
    for name in names:
        mine = [r for r in rows if r.transcriber == name]
        for loc in dict.fromkeys(r.locale for r in mine):
            grp = [r for r in mine if r.locale == loc]
            ok = [r for r in grp if r.error is None]
            mean_wer = f"{statistics.mean(r.wer for r in ok):.2f}" if ok else "-"
            mistakes = [r for r in ok if r.kept_mistake is not None]
            rate = (
                f"{100 * sum(bool(r.kept_mistake) for r in mistakes) / len(mistakes):.0f}%"
                if mistakes
                else "-"
            )
            lat = f"{statistics.median(r.latency_ms for r in ok):.0f}" if ok else "-"
            out.append(f"| {name} | {loc} | {len(grp)} | {mean_wer} | {rate} | {lat} |")
    if timings:
        out.append("\n## Call latency (5 runs each)\n")
        out.append("| call | median ms | runs ms |")
        out.append("|---|---|---|")
        for call, vals in timings.items():
            if isinstance(vals, str):
                out.append(f"| {call} | ERROR | {_md_cell(vals)} |")
                continue
            runs = ", ".join(f"{v:.0f}" for v in vals)
            out.append(f"| {call} | {statistics.median(vals):.0f} | {runs} |")
    return "\n".join(out)


@dataclass
class ABItem:
    label: str  # Q1, T2, ...
    a_model: str  # "haiku" | "sonnet"
    b_model: str


def assign_ab(labels: list[str], seed: int) -> list[ABItem]:
    rng = random.Random(seed)
    items = []
    for label in labels:
        pair = ["haiku", "sonnet"]
        rng.shuffle(pair)
        items.append(ABItem(label, pair[0], pair[1]))
    return items


@dataclass
class LLMCompareItem:
    label: str
    prompt: str
    ab: ABItem
    outputs: dict  # model key -> pydantic value, or str error
    kind: str = "help"
    errors: dict = field(default_factory=dict)


@dataclass
class LLMCompare:
    items: list[LLMCompareItem]
    cost: dict[str, float] = field(default_factory=dict)
    latencies_ms: dict[str, list[float]] = field(default_factory=dict)


def _context(transcript: dict, turns=None):
    from coach.ai.context import ConversationContext, TurnView

    views = [
        TurnView(i, t["speaker"], t["kind"], t["text"])
        for i, t in enumerate(turns if turns is not None else transcript.get("turns", []))
    ]
    return ConversationContext(
        language=transcript["language"],
        level=transcript.get("level", "A2"),
        scenario_title=transcript["scenario_title"],
        scenario_goal=transcript["scenario_goal"],
        coach_instructions=transcript.get("coach_instructions", ""),
        turns=views,
    )


def run_llm_compare(
    questions: list[str], transcripts: list[dict], llms: dict, seed: int
) -> LLMCompare:
    labels = [f"Q{i}" for i in range(1, len(questions) + 1)]
    labels += [f"T{i}" for i in range(1, len(transcripts) + 1)]
    ab = assign_ab(labels, seed)
    res = LLMCompare([], {k: 0.0 for k in llms}, {k: [] for k in llms})
    jobs = [(f"Q{i}", "help", q, None) for i, q in enumerate(questions, 1)]
    jobs += [(f"T{i}", "feedback", None, t) for i, t in enumerate(transcripts, 1)]
    for (label, kind, question, transcript), pair in zip(jobs, ab, strict=True):
        outputs = {}
        errors: dict[str, str] = {}
        for key, llm in llms.items():
            start = time.perf_counter()
            try:
                if kind == "help":
                    # Help questions use a neutral French-bank context.
                    ctx = _context({"language": "fr", "scenario_title": "Question libre",
                                    "scenario_goal": "Aider l'apprenant"}, turns=[])  # fmt: skip
                    r = llm.help_reply(ctx, question)
                else:
                    r = llm.feedback(_context(transcript))
                outputs[key] = r.value
                res.cost[key] += r.cost_usd
            except Exception as e:  # noqa: BLE001  record and continue
                outputs[key] = "ERROR (details in the key section)"
                errors[f"{label} {key}"] = str(e) or type(e).__name__
            res.latencies_ms[key].append((time.perf_counter() - start) * 1000)
        prompt = question if kind == "help" else _transcript_prompt(transcript)
        res.items.append(LLMCompareItem(label, prompt, pair, outputs, kind, errors))
    return res


def _transcript_prompt(t: dict) -> str:
    head = f"{t['scenario_title']} ({t['language']}): {t['scenario_goal']}"
    lines = [f"- {x['speaker']}: {x['text']}" for x in t.get("turns", [])]
    return "\n".join([head, *lines])


def _fmt_output(v) -> str:
    if isinstance(v, str):
        return v
    return "```json\n" + v.model_dump_json(indent=2) + "\n```"  # keeps Arabic readable


def render_llm_report(res: LLMCompare, timestamp: str) -> str:
    intro = "Models are hidden: judge A vs B, then check the key at the end."
    out = [f"# LLM comparison\n\nGenerated {timestamp}. {intro}\n"]
    for it in res.items:
        out.append(f"## {it.label} ({it.kind})\n")
        out.append("Input:\n\n" + "\n".join("> " + ln for ln in it.prompt.splitlines()) + "\n")
        out.append("### Option A\n\n" + _fmt_output(it.outputs[it.ab.a_model]) + "\n")
        out.append("### Option B\n\n" + _fmt_output(it.outputs[it.ab.b_model]) + "\n")
        out.append("Verdict (natural? corrections right?): \n")
    out.append("## Cost and latency\n")
    out.append("| model | total cost USD | median latency ms |")
    out.append("|---|---|---|")
    for key, cost in res.cost.items():
        lat = res.latencies_ms.get(key) or [0]
        out.append(
            f"| {key} ({MODELS.get(key, key)}) | {cost:.4f} | {statistics.median(lat):.0f} |"
        )
    out.append("\n## Answer key (do not read before judging)\n")
    out.append(
        "Key: " + " ".join(f"{i.label} A={i.ab.a_model} B={i.ab.b_model}" for i in res.items) + "\n"
    )
    for it in res.items:
        for who, msg in it.errors.items():
            out.append(f"Error {who}: {_md_cell(msg)}\n")
    return "\n".join(out)


def check_credentials(mode: str, settings, transcribers: list[str], env=None, timing=True):
    env = os.environ if env is None else env
    missing = []
    if mode == "speech":
        needs_azure = "azure" in transcribers or timing
        if needs_azure and not getattr(settings, "azure_speech_key", ""):
            missing.append("AZURE_SPEECH_KEY (and AZURE_SPEECH_REGION) for Azure speech")
        if "openai" in transcribers and not getattr(settings, "openai_api_key", None):
            missing.append("OPENAI_API_KEY for the OpenAI transcriber")
    if (mode == "llm" or timing) and not env.get("ANTHROPIC_API_KEY"):
        missing.append("ANTHROPIC_API_KEY for Claude")
    if missing:
        raise BakeoffError(
            "Missing credentials, set them in backend/.env or the environment:\n  - "
            + "\n  - ".join(missing)
        )


# ---------------------------------------------------------------- CLI glue


def load_settings():
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass
    # Unrelated required fields get placeholders so the bake-off runs without a full .env.
    for k, v in {
        "DATABASE_URL": "unused", "JWT_SECRET": "unused", "S3_ENDPOINT": "unused",
        "S3_PUBLIC_ENDPOINT": "unused", "S3_BUCKET": "unused", "S3_KEY": "unused",
        "S3_SECRET": "unused", "AZURE_SPEECH_KEY": "", "AZURE_SPEECH_REGION": "westeurope",
        "STT_USD_PER_MINUTE": "0", "TTS_USD_PER_MILLION_CHARS": "0",
    }.items():  # fmt: skip
        os.environ.setdefault(k, v)
    from coach.config import Settings

    return Settings()


def _read_yaml(path: Path):
    import yaml

    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or []
    except FileNotFoundError as e:
        raise BakeoffError(f"file not found: {path}") from e


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _timed(timings: dict, name: str, fn) -> None:
    try:
        timings[name] = time_calls(fn)
    except Exception as e:  # noqa: BLE001  keep the STT table even if timing fails
        timings[name] = str(e) or type(e).__name__


def speech_main(args, settings) -> None:
    from coach.ai.llm import ClaudeLLM
    from coach.speech.audio import to_wav16k
    from coach.speech.azure import AzureSynthesizer, AzureTranscriber
    from coach.speech.openai_stt import OpenAITranscriber

    names = [n.strip() for n in args.transcribers.split(",") if n.strip()]
    unknown = set(names) - {"azure", "openai"}
    if unknown:
        raise BakeoffError(f"unknown transcriber(s): {', '.join(sorted(unknown))}")
    check_credentials("speech", settings, names, timing=not args.skip_timing)
    clips = parse_clips(Path(args.clips))
    audio_dir = Path(args.audio_dir)
    missing = [c.file for c in clips if not (audio_dir / c.file).exists()]
    if missing:
        raise BakeoffError(f"audio files not found in {audio_dir}: {', '.join(missing)}")
    makers = {"azure": AzureTranscriber, "openai": OpenAITranscriber}
    transcribers = {n: makers[n](settings) for n in names}
    rows = run_speech(clips, transcribers, lambda c: to_wav16k((audio_dir / c.file).read_bytes()))
    timings: dict[str, list[float] | str] = {}
    if not args.skip_timing:
        synth = AzureSynthesizer(settings)
        _timed(
            timings,
            "AzureSynthesizer.synthesize",
            lambda: synth.synthesize("Bonjour, je voudrais ouvrir un compte.", "fr-FR"),
        )
        llm = ClaudeLLM(settings)
        ctx = _context({"language": "fr", "scenario_title": "A la banque",
                        "scenario_goal": "Ouvrir un compte"},
                       turns=[{"speaker": "learner", "kind": "practice",
                               "text": "Bonjour, je veux ouvrir un compte."}])  # fmt: skip
        _timed(timings, "ClaudeLLM.coach_reply", lambda: llm.coach_reply(ctx))
    _write(Path(args.out), render_speech_report(rows, timings, _now()))


def llm_main(args, settings) -> None:

    from coach.ai.llm import ClaudeLLM

    check_credentials("llm", settings, [])
    if not args.questions or not args.transcripts:
        raise BakeoffError("--llm needs --questions and --transcripts")
    questions = _read_yaml(Path(args.questions))
    transcripts = _read_yaml(Path(args.transcripts))
    if not isinstance(questions, list) or not isinstance(transcripts, list):
        raise BakeoffError("questions and transcripts files must each be a YAML list")
    llms = {k: ClaudeLLM(settings.model_copy(update={"tutor_model": m})) for k, m in MODELS.items()}
    res = run_llm_compare(questions, transcripts, llms, args.seed)
    _write(Path(args.out), render_llm_report(res, _now()))


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"wrote {path}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Speech and model bake-off (needs real API keys).")
    p.add_argument("--llm", action="store_true", help="LLM mode: compare haiku vs sonnet")
    p.add_argument("--clips", default="docs/bakeoff/clips.csv")
    p.add_argument("--audio-dir", default="docs/bakeoff/audio")
    p.add_argument("--transcribers", default="azure,openai")
    p.add_argument("--skip-timing", action="store_true",
                   help="skip the synthesize/coach_reply timing runs")  # fmt: skip
    p.add_argument("--questions", help="LLM mode: YAML list of help questions")
    p.add_argument("--transcripts", help="LLM mode: YAML list of sample transcripts")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", help="output markdown (default depends on mode)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.out:
        args.out = "docs/bakeoff/llm_compare.md" if args.llm else "docs/bakeoff/results.md"
    try:
        settings = load_settings()
        (llm_main if args.llm else speech_main)(args, settings)
    except BakeoffError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
