# Speaking Coach

A mobile app for Mauritanians to practise **speaking** French and English with an AI coach, with explanations in **Hassaniya / Arabic** whenever they get stuck.

The learner holds a short spoken conversation in an everyday situation (for example "À la banque"). After the conversation, they get a few corrections, which are saved to a personal notebook. They then review the mistakes by saying them aloud on a spaced schedule.

> **Status:** plan 1 (the core loop) is built and tested. It has not yet been checked end to end on a real phone with real provider keys; see [What's left before the first real test](#whats-left-before-the-first-real-test).

## What a learner can do today

- Sign in (development mode) and give consent to recording.
- Choose a situation and hold a spoken conversation with the coach. They hold the mic to talk, and the coach answers out loud.
- Ask for help at any time in Hassaniya or Arabic, by typing or speaking. They can also get a hint or hear the coach's last line again, more slowly.
- After the conversation, get up to 5 corrections, each with the reason in Arabic script and audio of the correct sentence.
- Find every correction in the notebook, and save any phrase from a conversation by long-pressing it.
- Review due mistakes by saying them aloud. Each one comes back after 1, 3 and 7 days, and counts as mastered after 3 correct answers in a row.
- Delete their recordings, or their whole account, from the settings screen.

## How it works

The voice flow is **turn by turn**:

```
phone records a clip ──► backend ──► speech-to-text (Azure)
                                     ──► coach reply (Claude)
                                     ──► text-to-speech (Azure)
phone plays the reply ◄── text + audio link ◄──┘
```

- **App** (`app/`): Flutter, for Android and iOS from one codebase. Android 7+ (minSdk 24). Every user-facing string is in French for now, in `app/lib/l10n/app_fr.arb`.
- **Backend** (`backend/`): Python 3.12 with FastAPI, PostgreSQL and S3-compatible storage (MinIO in development). API keys never ship in the app; every AI call goes through the backend.
- **AI models:** both are set in `backend/.env`.
  - **Claude Haiku 5.5** for coach replies, hints and short explanations.
  - **Claude Sonnet 5.5** for Hassaniya help and the post-session corrections.
  - A planned side-by-side check may move everything to the cheaper Haiku.
- **Speech:** Azure Speech handles transcription, pronunciation scores and the coach's voice. OpenAI transcription is available as an alternative.
- **Limits per session:**
  - 10 minutes;
  - 40 learner turns;
  - a configurable AI cost cap.

  When a limit is reached, the conversation ends and feedback is still generated.
- **Privacy:**
  - Recording needs consent first.
  - Conversation audio is deleted after 30 days by a daily job.
  - Text is kept while the account exists.

## Repository layout

| Path | What's there |
|---|---|
| `app/` | Flutter app. `lib/screens/` holds the screens, `lib/conversation/` and `lib/review/` the screen logic, `lib/api/` the backend client |
| `backend/coach/` | FastAPI app. `routers/` holds the HTTP endpoints, `conversation.py`, `feedback.py` and `notebook.py` the core logic, `ai/` the Claude prompts, `speech/` the speech providers |
| `backend/coach/content/` | Scenarios (`scenarios/*.yaml`) and the Hassaniya help examples |
| `backend/tests/`, `app/test/` | Automated tests |
| `backend/scripts/speech_bakeoff.py` | Compares speech providers and the two Claude models on your own recordings |
| `docs/runbook-dev.md` | **Full guide**: setup, environment variables, running on a phone, the end-to-end checklist |
| `docs/bakeoff/` | How to run the provider and model comparison, and where to record the decisions |
| `2026-12-04-speaking-coach-design.md` | The product design (the "why") |
| `docs/superpowers/plans/` | The implementation plan for this first version |

## Quick start (development)

You need Docker, [uv](https://docs.astral.sh/uv/), Flutter, the Android SDK and JDK 21. The [runbook](docs/runbook-dev.md#1-prerequisites-and-one-time-setup) gives the details.

```bash
# 1. Database and storage
docker compose up -d

# 2. Backend
cd backend
uv sync
cp .env.example .env          # then add your Azure and Anthropic keys
uv run alembic upgrade head
uv run uvicorn coach.main:create_app --factory --host 0.0.0.0 --port 8000

# 3. App, on a phone on the same Wi-Fi (in another terminal)
cd app
flutter run --dart-define=API_URL=http://<your-computer-LAN-IP>:8000
```

For audio to play on the phone, set `S3_PUBLIC_ENDPOINT=http://<your-computer-LAN-IP>:9000` in `backend/.env`. To test over mobile data instead, follow [section 2.4 of the runbook](docs/runbook-dev.md#24-the-app-on-your-phone-over-mobile-data-release-build-tunnels), and read its security warning first.

## Running the tests

```bash
(cd backend && uv run pytest)                 # needs `docker compose up -d`
(cd app && flutter analyze && flutter test)
```

`RUN_LIVE=1 uv run pytest -m live` makes one real Claude call. It needs `ANTHROPIC_API_KEY` exported in your shell.

## Configuration

Everything is set in `backend/.env`. [Section 3 of the runbook](docs/runbook-dev.md#3-environment-variables-backendenv) lists every variable with its default. The most important ones:

| Variable | Purpose |
|---|---|
| `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` | Speech-to-text, pronunciation scores, voices |
| `ANTHROPIC_API_KEY` | Claude |
| `COACH_MODEL`, `TUTOR_MODEL` | Which Claude model does which job |
| `SESSION_COST_CAP_USD` | Maximum AI spend per session |
| `DEV_AUTH` | `true` enables the development sign-in. Never use it on a public server |

## What's left before the first real test

These need the project owner; the runbook has a checklist for each.

1. **Keys:** create the Azure Speech resource and get an Anthropic key, then put both in `backend/.env`.
2. **Bake-off:** record about 20 clips and compare the providers and models ([docs/bakeoff/README.md](docs/bakeoff/README.md)). Then set the chosen options and real prices in `.env`.
3. **Hassaniya examples:** write 6–8 native-checked examples in `backend/coach/content/hassaniya_examples.yaml`. Until then, the backend warns at startup that help explanations are unguided.
4. **Phone check:** do a full lesson over mobile data and record the session cost and the time per turn ([runbook sections 7–8](docs/runbook-dev.md#7-end-to-end-walkthrough-owner-action)).

## Roadmap

- **Plan 2:** conversation history with replay, all situations in French and English, the Arabic interface (right to left), a placement test, and a daily streak.
- **Plan 3:** phone-number accounts, credits and payment.
- **Plan 4:** store builds, privacy disclosures and a pilot with real learners.
