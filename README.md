# Deskline

Deskline is a real-time AI voice receptionist for appointment-based businesses. It answers questions, checks availability, and books, reschedules, or cancels appointments after the caller confirms. Each workspace configures its own services, working hours, and business information.

## Features

- **Voice receptionist** with streaming audio, live transcripts, and interruption handling through a browser microphone.
- **Appointment management** with a calendar and daily agenda, transactional booking, and optional Google Calendar sync.
- **Business workspaces** with sign-up, password recovery, onboarding, and workspace-specific settings.
- **Knowledge base** with FAQs and plain-text or Markdown uploads. The agent searches saved content using PostgreSQL full-text search.
- **Conversation history and analytics** with saved transcripts, tool outcomes, call volume, task completion, and response latency.

## Architecture

| Component | Responsibility |
| --- | --- |
| Next.js frontend | Landing page, public voice demo, onboarding, and business dashboard |
| FastAPI backend | Authentication, workspace authorization, appointments, knowledge, and conversation data |
| LiveKit voice worker | WebRTC sessions, turn detection, streaming Deepgram transcription, Gemini tool calls, and ElevenLabs speech |
| PostgreSQL and Alembic | Persistent data, booking constraints, and schema migrations |
| Google Calendar worker | Optional outbound sync with retries and reconciliation |

Appointment writes go through the backend. PostgreSQL holds the authoritative booking schedule. The public demo uses its own configuration, while signed-in voice sessions use the business associated with the account.

## Run locally

The commands below use Windows PowerShell. Install Python 3.14, Node.js 22, pnpm 10, and either Docker Compose or PostgreSQL 17.

### Install dependencies

From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
pnpm.cmd --dir apps/frontend install --frozen-lockfile
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

### Start PostgreSQL and migrate

```powershell
docker compose up -d --wait postgres
.\.venv\Scripts\python.exe -m alembic upgrade head
```

If you use an existing PostgreSQL instance, start it and set `DATABASE_URL` in the root `.env` before running Alembic. The Compose configuration listens on port 5432. Successful API health checks alone do not verify PostgreSQL connectivity. If sign-up fails, check that the database is running at the configured port and run `alembic current`.

### Configure voice

Fill in the following values in the root `.env`. Use `.env.example` as the configuration reference and keep secrets out of Git.

| Variable | Purpose |
| --- | --- |
| `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | LiveKit server URL and credentials from the same project |
| `DEEPGRAM_API_KEY` | Streaming speech recognition |
| `GOOGLE_API_KEY` | Gemini Developer API access |
| `ELEVEN_API_KEY` | Streaming speech synthesis |
| `DESKLINE_APPOINTMENT_API_KEY` | Shared backend and voice-worker secret of at least 32 bytes for workspace calls |

Gemini is the default LLM provider. The model and voice can be configured through `LLM_MODEL` and `ELEVEN_VOICE_ID`.

### Start the application

Run each command from the repository root in a separate terminal:

```powershell
.\.venv\Scripts\python.exe -m uvicorn apps.backend.main:app --host 127.0.0.1 --port 8000
.\.venv\Scripts\python.exe -m apps.voice_agent.agent dev
pnpm.cmd --dir apps/frontend dev
```

Open the [homepage](http://127.0.0.1:3000/), try the [browser demo](http://127.0.0.1:3000/demo), or [create a workspace](http://127.0.0.1:3000/sign-up). Wait for the LiveKit worker to register before making a call. The [FastAPI docs](http://127.0.0.1:8000/docs) list the available endpoints.

### Optional integrations

- **Google Calendar**. Enable the Calendar API, create a Desktop OAuth client, save it as `.local/calendar-client.json`, and set `GOOGLE_CALENDAR_ID` in `.env`. Run `python -m apps.backend.calendar_auth` and then `python -m apps.backend.calendar_sync` with the project virtual environment. Calendar updates flow from Deskline to Google Calendar.
- **Password recovery**. For local development, set `AUTH_LOCAL_OUTBOX=1` and use the loopback `DESKLINE_PUBLIC_ORIGIN` from `.env.example`. Reset emails appear under `.local/account-mail`. For hosted email, configure the `AUTH_SMTP_*` settings and an HTTPS public origin.
- **Sample business**. To populate the configured demo business, run `python -m apps.backend.seed_business docs/sample-business.json` with the project virtual environment.

## Testing

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
pnpm.cmd --dir apps/frontend build
```

For database integration tests, migrate a separate PostgreSQL test database and set `DESKLINE_TEST_DATABASE_URL` to that database.

See [benchmark results](BENCHMARKS.md) for measured behavior and the [booking specification](docs/booking/booking-spec.md) for the sample booking rules.
