# Deskline project status

## Day 1

- The local workspace contains the Next.js browser playground, FastAPI token service, and LiveKit worker.
- FastAPI issues short-lived, microphone-only publishing grants for individual rooms. The worker uses explicit dispatch and preloads Silero VAD.
- Verified locally on Windows: Next.js production build and TypeScript checks, three token API tests, Silero prewarming, and an HTTP smoke test through the Next.js token proxy with fake credentials.
- Gemini 3.5 Flash-Lite is the default LLM, using the official LiveKit Google plugin. Live testing on the confirmed Free Tier streamed a text reply, emitted a structured function call, and streamed a reply based on the synthetic tool result.
- Verified the browser voice loop with the Free Tier Bella voice. The [Day 1 benchmark](BENCHMARKS.md) contains six timed replies, with a 1.611 s median and 2.550 s p95.
- Fixed LiveKit plugin registration on Windows job threads and added a regression test. The eight local tests pass. Playground sessions have LiveKit recording disabled.
- The booking engine and Calendar synchronization are Day 2 work. PostgreSQL will own appointment state, and a durable outbox will drive Calendar synchronization.
