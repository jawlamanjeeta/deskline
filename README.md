# Deskline

Deskline is a real-time voice receptionist designed for businesses of all kinds. The fictional barbershop in the booking spec is an example of how a business can define its own services, hours, and appointment rules.

The browser playground connects to a LiveKit worker over WebRTC. FastAPI issues a short-lived room token and dispatches the worker. The worker uses Deepgram for streaming transcription, Gemini for streaming text and function calls, and ElevenLabs for speech synthesis.

## Local setup on Windows

Use Python 3.14, Node.js 22, and pnpm 11. Run the setup from the repository root in PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
pnpm.cmd --dir apps/frontend install --frozen-lockfile
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

### Configure the voice providers

Open the root `.env` file locally. It is ignored by Git.

| Variable | Where to find it |
|---|---|
| `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | [LiveKit Cloud](https://cloud.livekit.io/). Use the project's `wss://` URL and the key and secret from the same project. |
| `DEEPGRAM_API_KEY` | [Deepgram Console](https://console.deepgram.com/). |
| `GOOGLE_API_KEY` | [Google AI Studio](https://aistudio.google.com/api-keys). Use a Gemini Developer API key from a Free Tier project with billing disabled. |
| `ELEVEN_API_KEY` | [ElevenLabs developer settings](https://elevenlabs.io/app/settings/api-keys). Deskline defaults to the premade Bella voice. Use a premade voice with a Free Tier API key. |

The default settings are `LLM_PROVIDER=gemini` and `LLM_MODEL=gemini-3.5-flash-lite`. The worker uses the [official LiveKit Google plugin](https://docs.livekit.io/agents/models/llm/gemini/) with the Gemini Developer API. Visit [Google's pricing page](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite) for free-tier availability.

To switch back to Groq later, install `livekit-plugins-groq==1.9.2`, set `LLM_PROVIDER=groq`, provide `GROQ_API_KEY`, and clear `LLM_MODEL` to use the Groq default or set it to a supported Groq model. Restart the worker after changing providers.

### Start a browser call

From the repository root, open three PowerShell terminals and run one command in each.

```powershell
.\.venv\Scripts\python.exe -m uvicorn apps.backend.main:app --host 127.0.0.1 --port 8000
.\.venv\Scripts\python.exe -m apps.voice_agent.agent dev
pnpm.cmd --dir apps/frontend dev
```

Wait for the LiveKit worker to register. Open [Voice playground](http://127.0.0.1:3000), select **Start call**, grant microphone access, and wait for the greeting. Ask a short question, listen for the reply, try mute and unmute, then select **End call**.

The local backend health check is available at [127.0.0.1:8000/health](http://127.0.0.1:8000/health). The token endpoint is for the loopback-only playground. Authenticate callers and apply rate limits before exposing it publicly.

### Verify the local build

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
pnpm.cmd --dir apps/frontend build
```

## Day 2 appointment API

Run `docker compose up -d postgres` or use an existing local PostgreSQL instance. Set `DATABASE_URL` and `DESKLINE_BUSINESS_SLUG` in the root `.env` and set `DESKLINE_APPOINTMENT_API_KEY` to a random secret shared by the backend and voice worker. The loopback voice token route remains separate. Keep appointment API access private until operator authentication is added.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m apps.backend.seed_business docs/sample-business.json
```

Copy the sample JSON to define a different business, with its own time zone, services, resources, and weekly hours. Set `DESKLINE_BUSINESS_SLUG` to the matching slug and restart the API. The API selects that business server-side and uses PostgreSQL for slot availability. The API description is at [localhost:8000/docs](http://127.0.0.1:8000/docs).

With the appointment API configured, the voice worker loads that business's services and hours. In the playground, ask for an available service and time. Deskline reads back the proposed change and waits for a separate yes. Keep the appointment reference for a later cancellation or reschedule.

For database integration tests, migrate a separate PostgreSQL test database and point `DESKLINE_TEST_DATABASE_URL` to it before running the test suite.

### Google Calendar sync

1. Create a dedicated Google Calendar owned by the Google account you will authorize. Copy its calendar ID into `GOOGLE_CALENDAR_ID` in the root `.env`.
2. In Google Cloud, enable the Calendar API and create a **Desktop app** OAuth client. If the consent screen is in Testing, add your Google account as a test user. Save the client JSON as `.local/calendar-client.json`. [Google Calendar OAuth setup](https://developers.google.com/workspace/calendar/api/quickstart/python)
3. Run the authorization command and sign in as the calendar owner. The OAuth client file and saved refresh token are private.

```powershell
.\.venv\Scripts\python.exe -m apps.backend.calendar_auth
.\.venv\Scripts\python.exe -m apps.backend.calendar_sync
```

The worker projects Deskline appointments into the configured calendar. It retries failed jobs and uses stable event IDs to avoid duplicates. PostgreSQL remains the source for availability. Keep bookings and busy times in Deskline, because this worker sends updates to Google Calendar in one direction. The appointment lookup endpoint reports whether the latest change is pending, retrying, or synced.

Use `-m apps.backend.calendar_sync --once` to process ready jobs and exit. Add `--reconcile` to queue appointments for re-sync.

See [project status](PROJECT_STATUS.md) for verification and pending work, [benchmarks](BENCHMARKS.md) for measurement notes, and the [booking spec](docs/phase-1/booking-spec.md) for the demo business rules.
