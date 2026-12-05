# Dev runbook

How to run the Speaking coach backend and app on your machine, and how to do the end-to-end
check on a real phone. Everything below was checked on Ubuntu 24.04 unless marked "owner action".

## 1. Prerequisites and one-time setup

| Tool | Where / how |
|---|---|
| Docker + compose | `docker compose` must work for your user |
| uv (Python) | `uv sync` inside `backend/` installs everything (ffmpeg comes from the `imageio-ffmpeg` pip package, no system ffmpeg needed) |
| JDK 21 | needed by Gradle; check with `java -version` |
| Flutter | `~/development/flutter/bin` (add to PATH: `export PATH=$HOME/development/flutter/bin:$PATH`) |
| Android SDK | `~/Android/Sdk` (set `ANDROID_HOME=$HOME/Android/Sdk` if Flutter does not find it; `flutter doctor` tells you) |
| cloudflared | only for the mobile-data option (section 2.4) |

One-time:

    cd backend
    uv sync
    cp .env.example .env      # then fill the keys, see section 3

The first Gradle build took about 45 minutes on this connection. It is cached now, so later builds are fast.

## 2. Daily start

### 2.1 Services

    docker compose up -d      # from the repo root
    docker compose ps         # both should be Up (db healthy)

- Postgres: container `speakingcoach-db` (`postgres:16`), host port **5435**, user/password `coach`/`coach`, databases `coach` (dev) and `coach_test` (tests).
- MinIO: container `speakingcoach-minio` (`minio/minio:RELEASE.2024-12-18T13-15-44Z`), S3 API on **9000**, console on **9001** (login `minio` / `minio12345`).

### 2.2 Migrate and start the backend

Always from `backend/` (the `.env` file is read from the current directory):

    cd backend
    uv run alembic upgrade head
    uv run uvicorn coach.main:create_app --factory --host 0.0.0.0 --port 8000 2>&1 | tee ../backend.log

- `--host 0.0.0.0` is needed so the phone can reach it over the LAN. Use `127.0.0.1` if you only use an emulator.
- Startup creates the MinIO bucket, seeds the scenarios, and logs a warning when Hassaniya examples have `reviewed: false` or when none is reviewed. The `coach` log lines go to the console. A healthy start prints:

        WARNING coach.ai.hassaniya: no reviewed Hassaniya examples: help explanations are unguided
        INFO coach: seeded 1 scenario file(s)
        INFO:     Application startup complete.

  (each `coach` line is prefixed by a timestamp). A malformed `hassaniya_examples.yaml` or a `COACH_MODEL`/`TUTOR_MODEL` missing from `MODEL_PRICES` stops the start with a clear message.
- Check it: `curl -s -o /dev/null -w "%{http_code}\n" localhost:8000/docs` should print `200`.
- `DEV_AUTH=true` enables `POST /dev/login`, which the app uses to sign in (no real accounts yet).

### 2.3 The app on your phone, over the LAN (debug build)

Phone and computer on the same Wi-Fi. Find your LAN IP (`hostname -I`). In `backend/.env` set
`S3_PUBLIC_ENDPOINT=http://<LAN-IP>:9000` and restart the backend: audio links are presigned
URLs that the phone itself opens, so they must point at an address the phone can reach.
Open ports 8000 and 9000 on the firewall if you use one (`sudo ufw allow 8000/tcp`, `sudo ufw allow 9000/tcp`).

    cd app
    flutter run --dart-define=API_URL=http://<LAN-IP>:8000

Debug builds allow plain HTTP (`usesCleartextTraffic` is set in `app/android/app/src/debug/AndroidManifest.xml`).
Without `--dart-define` the app uses `http://localhost:8000`, which only works on an emulator with port forwarding.

### 2.4 The app on your phone, over mobile data (release build, tunnels)

Release builds do **not** allow cleartext HTTP (the permission is only in the debug manifest), so
a release APK needs HTTPS. The tunnels give you that.

> **Warning: exposure.** While a tunnel is up, anyone who has its URL can reach your machine. With
> `DEV_AUTH=true` they can create users through the API tunnel and spend your Azure and Anthropic money.
> The MinIO tunnel is protected only by the storage credentials, which default to `minio` / `minio12345`.
> So: keep tunnels up only during the test, do not share or post the URLs, change `MINIO_ROOT_USER` /
> `MINIO_ROOT_PASSWORD` (docker compose) and `S3_KEY` / `S3_SECRET` (`backend/.env`) before tunnelling,
> and stop both tunnels (Ctrl+C) when you are done.

1. Tunnel the API: `cloudflared tunnel --url http://localhost:8000` and note the `https://....trycloudflare.com` URL.
2. Tunnel MinIO in a second terminal: `cloudflared tunnel --url http://localhost:9000` and note its URL.
3. In `backend/.env` set `S3_PUBLIC_ENDPOINT=<MinIO tunnel URL>` (no trailing slash) and restart the backend. Presigned URLs are signed for that exact host, so if the tunnel URL changes (it does on each restart), update `.env` and restart again.
4. Build and install (phone connected by USB with debugging on):

        cd app
        flutter build apk --release --dart-define=API_URL=<API tunnel URL>
        flutter install

The release build is signed with the debug keys (the Flutter template default in
`app/android/app/build.gradle.kts`). That installs fine for testing; it is not suitable for a store.
The API URL is baked into the APK, so a new API tunnel URL means a new build.

## 3. Environment variables (`backend/.env`)

Read by `coach/config.py`. "Required" means the backend refuses to start without it. The values in `.env.example` are provisional.

| Name | Required | Default | Purpose |
|---|---|---|---|
| `DATABASE_URL` | yes | none | Dev DB, `postgresql+psycopg://coach:coach@localhost:5435/coach` |
| `TEST_DATABASE_URL` | tests only | none | Test DB on the same server, `.../coach_test` |
| `JWT_SECRET` | yes | none | Signs login tokens; change it outside dev |
| `DEV_AUTH` | no | `false` | `true` mounts `/dev/login` (needed for now) |
| `S3_ENDPOINT` | yes | none | MinIO address the backend uses (`http://localhost:9000`) |
| `S3_PUBLIC_ENDPOINT` | yes | none | Address put in presigned audio URLs; must be reachable from the phone (LAN IP or tunnel) |
| `S3_BUCKET` | yes | none | Bucket name, `coach-audio` (created at startup) |
| `S3_KEY`, `S3_SECRET` | yes | none | MinIO credentials, `minio` / `minio12345` |
| `S3_ENSURE_BUCKET` | no | `true` | Create the bucket at startup |
| `AZURE_SPEECH_KEY` | yes | none | Azure Speech key (STT, pronunciation, TTS). Empty works only for tests |
| `AZURE_SPEECH_REGION` | yes | none | e.g. `westeurope` |
| `ANTHROPIC_API_KEY` | for real use | none | Claude calls. Read from `backend/.env` (or the shell environment); if unset, the SDK falls back to `ant auth login` credentials |
| `OPENAI_API_KEY` | no | none | Only if `TRANSCRIBER=openai` |
| `OPENAI_TRANSCRIBE_MODEL` | no | `gpt-4o-transcribe` | OpenAI STT model |
| `TRANSCRIBER` | no | `azure` | `azure` or `openai` (Task 4 decision) |
| `HELP_SPEECH_LOCALE` | no | `ar-SA` | Locale used to transcribe Arabic help questions (Task 4 decision) |
| `AZURE_VOICE_FR`, `AZURE_VOICE_EN` | no | `fr-FR-DeniseNeural`, `en-US-JennyNeural` | TTS voices |
| `COACH_MODEL` | no | `claude-haiku-5-5` | Coach replies, hints, glosses |
| `TUTOR_MODEL` | no | `claude-sonnet-5-5` | Hassaniya help, feedback and corrections (Task 4 decision) |
| `STT_USD_PER_MINUTE` | yes | none (`.env.example`: 0.0167) | Price for the cost meter. Provisional until Task 4 |
| `TTS_USD_PER_MILLION_CHARS` | yes | none (`.env.example`: 15.0) | Same. Provisional until Task 4 |
| `SESSION_MAX_SECONDS` | no | `600` | Hard cap on a session's length |
| `SESSION_MAX_LEARNER_TURNS` | no | `40` | Hard cap on learner turns |
| `SESSION_COST_CAP_USD` | no | `0.30` | Cost cap per session (warning log at 80 %); placeholder until prices are final |

## 4. Tests

    cd backend
    uv run pytest -q                  # unit + API tests (181 passed, 1 skipped at the time of writing)
    uv run pytest -m integration      # needs `docker compose up -d` (MinIO and the test DB)
    RUN_LIVE=1 uv run pytest -m live  # real Claude API; test settings skip .env, so export ANTHROPIC_API_KEY in the shell (or ant auth login)

    cd app
    flutter analyze
    flutter test

The plain `uv run pytest` already runs the integration-marked tests when compose is up; `live` tests are skipped unless `RUN_LIVE=1`.

## 5. Daily audio purge

`coach/jobs/purge_audio.py` deletes conversation audio older than 30 days (text and mistake audio are kept). It reads `backend/.env`, so run it from `backend/`. Example crontab line (`crontab -e`), daily at 03:15:

    15 3 * * * cd "/home/emin/Documents/AI Projects/Speaking coach/backend" && $HOME/.local/bin/uv run python -m coach.jobs.purge_audio >> $HOME/purge.log 2>&1

Adjust the `uv` path to the output of `which uv`.

## 6. Owner checklist before the end-to-end check (open TODOs for Emin)

- [ ] Run the bake-off (record clips, run the script with keys, judge Haiku vs Sonnet). Steps: [docs/bakeoff/README.md](bakeoff/README.md); script: `backend/scripts/speech_bakeoff.py`; record results in `docs/bakeoff/decisions.md`.
- [ ] Put the Task 4 decisions in `backend/.env`: `TRANSCRIBER`, `HELP_SPEECH_LOCALE`, `TUTOR_MODEL`, `STT_USD_PER_MINUTE`, `TTS_USD_PER_MILLION_CHARS`, and then a sensible `SESSION_COST_CAP_USD`.
- [ ] Write and review the Hassaniya help examples in `backend/coach/content/hassaniya_examples.yaml` (currently an empty list `[]`). Set `reviewed: true` only after you checked each one. Unreviewed entries log a startup warning and must not reach real users.
- [ ] Real keys in `backend/.env`: `AZURE_SPEECH_KEY` and `AZURE_SPEECH_REGION`, and Anthropic via `ANTHROPIC_API_KEY` in `.env` or `ant auth login`.
- [ ] Android phone with USB debugging, and `cloudflared` installed (section 2.4).

## 7. End-to-end walkthrough (owner action)

Goal: prove the core loop on a real phone over mobile data.

1. `docker compose up -d`, then start both tunnels (section 2.4, steps 1-2). Put the MinIO tunnel URL in `S3_PUBLIC_ENDPOINT`.
2. Start the backend and keep the log: `uv run uvicorn coach.main:create_app --factory --host 0.0.0.0 --port 8000 2>&1 | tee ../backend.log`. Confirm the Hassaniya warnings match what you expect, and that `seeded` is printed.
3. Build and install the release APK against the API tunnel URL (section 2.4, step 4). Turn Wi-Fi off on the phone.
4. First launch: the consent screen appears. Accept.
5. Pick the scenario "À la banque" and start.
6. Hold a conversation of about 5 minutes. Make at least 2 deliberate mistakes and ask 1 help question in Hassaniya (the help button).
7. End the conversation. Wait for the feedback screen.
8. Check: 3 to 5 corrections, each with the original, the corrected sentence, a reason in Arabic, and playable audio.
9. Open the notebook: the corrections are listed.
10. Make one mistake due now. Find its id, then update it:

        docker exec speakingcoach-db psql -U coach -d coach -c "SELECT id, original, corrected, status, due_at FROM mistakes ORDER BY created_at DESC;"
        docker exec speakingcoach-db psql -U coach -d coach -c "UPDATE mistakes SET due_at = now() - interval '1 minute' WHERE id = '<id from the list>';"

11. In the app, open the spoken review. The mistake is offered. Answer it correctly by voice once, then repeat the exercise (set `due_at` again) and answer wrongly once. Note what the app says each time.
12. Note any bug, odd wording or slow moment in the "Observations" block below.

## 8. Results (fill in after the walkthrough)

### 8.1 Session cost

    docker exec speakingcoach-db psql -U coach -d coach -c "SELECT id, status, duration_s, ai_cost_usd, cost_warned FROM sessions ORDER BY created_at DESC LIMIT 1;"

Compare `ai_cost_usd` with `SESSION_COST_CAP_USD` (in `.env`). Feedback generation is exempt from the cap, so the final cost can pass the cap slightly.

- Date of the test: ____
- `SESSION_COST_CAP_USD`: ____
- `ai_cost_usd` of the test session: ____
- Under the cap? ____ (`cost_warned` = ____)

### 8.2 Median turn latency

Each learner turn logs one line, for example:
`2026-12-05 12:30:01,234 INFO coach.conversation: turn done session_id=<id> stt_ms=<n> llm_ms=<n> tts_ms=<n> total_ms=<n>`. With the log saved in `backend.log` (section 7, step 2), the median `total_ms`:

    grep 'turn done' backend.log | grep -o 'total_ms=[0-9]*' | cut -d= -f2 | sort -n | awk '{a[NR]=$1} END{print NR" turns, median total_ms = " ((NR%2)?a[(NR+1)/2]:(a[NR/2]+a[NR/2+1])/2)}'

For the median of one stage, replace `total_ms` with `stt_ms`, `llm_ms` or `tts_ms`.

- Number of turns: ____
- Median total_ms: ____ (stt ____, llm ____, tts ____)
- Acceptable for conversation (roughly under 3 s)? ____

### 8.3 Observations

- ____

## 9. Troubleshooting

- **Gradle fails after installing or changing the JDK** (old daemon with the wrong Java): `cd app/android && ./gradlew --stop`, then build again.
- **The phone cannot reach the backend:** check that the backend runs with `--host 0.0.0.0`; that you used the computer's current LAN IP (`hostname -I`; it can change); that the firewall allows 8000 and 9000; that phone and computer are on the same network (guest Wi-Fi often isolates devices). A release APK cannot use `http://`: use the tunnel `https://` URL. Test from the phone's browser first: `http://<LAN-IP>:8000/docs`.
- **Audio does not play (the text is fine):** `S3_PUBLIC_ENDPOINT` is wrong. It must be the address the phone can open (LAN IP or MinIO tunnel), set before the backend started. If a tunnel URL changed, update `.env` and restart the backend; old presigned links stay signed for the old host.
- **The backend does not start:** a missing required variable (section 3) is reported by name. Run it from `backend/` so `.env` is found.
