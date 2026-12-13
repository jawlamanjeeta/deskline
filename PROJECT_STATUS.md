# Deskline project status

## Day 1

- The local workspace contains the Next.js browser playground, FastAPI token service, and LiveKit worker.
- FastAPI issues short-lived, microphone-only publishing grants for individual rooms. The worker uses explicit dispatch and preloads Silero VAD.
- Verified locally on Windows: Next.js production build and TypeScript checks, three token API tests, Silero prewarming, and an HTTP smoke test through the Next.js token proxy with fake credentials.
- Gemini 3.5 Flash-Lite is the default LLM, using the official LiveKit Google plugin. Live testing on the confirmed Free Tier streamed a text reply, emitted a structured function call, and streamed a reply based on the synthetic tool result.
- The browser-to-voice end-to-end check and latency baseline are pending.
- The booking engine and Calendar synchronization are Day 2 work. PostgreSQL will own appointment state, and a durable outbox will drive Calendar synchronization.

Suggested milestone commit message: `feat: scaffold Deskline and wire browser voice playground`
