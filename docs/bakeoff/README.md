# Bake-off: speech and model comparison

The script `backend/scripts/speech_bakeoff.py` compares speech-to-text providers and the
two Claude models. It needs real API keys, so you run it yourself. Everything below happens
from the `backend/` folder with your keys in `backend/.env`.

## 1. Record and describe the clips

1. Record about 20 short clips on your phone: 8 in French and 6 in English, in your normal
   Mauritanian accent. Make about half of them contain a deliberate grammar mistake.
   Also record 6 help questions in Arabic/Hassaniya.
2. Put the audio files in `docs/bakeoff/audio/` (this folder is git-ignored).
3. Fill `docs/bakeoff/clips.csv`. Columns: `file, locale, verbatim_reference, has_mistake`.
   The reference is exactly what you said, mistakes included. Use `fr-FR`, `en-US`, and for
   the Arabic clips try both `ar-SA` and `ar-MA` (one row per locale per clip).

## 2. Run the speech comparison

    uv run python scripts/speech_bakeoff.py --clips ../docs/bakeoff/clips.csv \
      --audio-dir ../docs/bakeoff/audio --out ../docs/bakeoff/results.md

It reports WER, latency, and whether each transcriber kept your deliberate mistake, for
Azure and OpenAI, plus 5 timed runs of speech synthesis and a coach reply.

## 3. Run the model comparison

1. Write about 10 help questions (Arabic/Hassaniya, not already in `hassaniya_examples.yaml`)
   in `docs/bakeoff/llm_questions.yaml`, and 3 sample transcripts with known mistakes in
   `docs/bakeoff/llm_transcripts.yaml` (see the `.example.yaml` files).
2. Run:

       uv run python scripts/speech_bakeoff.py --llm \
         --questions ../docs/bakeoff/llm_questions.yaml \
         --transcripts ../docs/bakeoff/llm_transcripts.yaml \
         --out ../docs/bakeoff/llm_compare.md

3. Read `llm_compare.md` without looking at the key at the bottom. For each item note which
   option sounds natural Hassaniya and which corrections are right, then check the key.

## 4. Decide and record

Write the decisions in `docs/bakeoff/decisions.md` (not `results.md`, which is overwritten on every run) and set them in `backend/.env`:

- `TRANSCRIBER` (azure or openai) and `HELP_SPEECH_LOCALE` (ar-SA or ar-MA).
- `TUTOR_MODEL`: if Haiku is as good as Sonnet, use `claude-haiku-5-5`.
- Measured turn latency (target: upload + STT + LLM + TTS within 3 seconds on your mobile network).
- `STT_USD_PER_MINUTE` and `TTS_USD_PER_MILLION_CHARS`: copy from the providers' pricing pages.
- In `backend/coach/costs.py`, verify the haiku and sonnet-5 `cache_read` prices (marked
  "verify in Task 4").

## 5. Hassaniya examples

Write 6 to 8 reviewed entries in `backend/coach/content/hassaniya_examples.yaml`: the question
as a learner would type it, the answer in Hassaniya register in Arabic script, and the
phrase to try, with `reviewed: true`.
