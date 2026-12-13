# Deskline project status

## Browser voice

- The local workspace contains the Next.js browser playground, FastAPI token service, and LiveKit worker.
- FastAPI issues short-lived, microphone-only publishing grants for individual rooms. The worker uses explicit dispatch and preloads Silero VAD.
- Verified locally on Windows: Next.js production build and TypeScript checks, three token API tests, Silero prewarming, and an HTTP smoke test through the Next.js token proxy with fake credentials.
- Gemini 3.5 Flash-Lite is the default LLM, using the official LiveKit Google plugin. Live testing on the confirmed Free Tier streamed a text reply, emitted a structured function call, and streamed a reply based on the synthetic tool result.
- Verified the browser voice loop with the Free Tier Bella voice. The [browser voice benchmark](BENCHMARKS.md) contains six timed replies, with a 1.611 s median and 2.550 s p95.
- Fixed LiveKit plugin registration on Windows job threads and added a regression test. The eight local tests pass. Playground sessions have LiveKit recording disabled.

## Appointments and Calendar sync

- PostgreSQL owns appointment state. The appointment API checks availability, books, reschedules, and cancels for a configured business.
- Real PostgreSQL tests cover working hours, overlapping concurrent bookings, tenant-scoped lookups, confirmation validation, and idempotent retries.
- Appointment writes and Calendar outbox records commit together.
- Verified sync against a dedicated Google Calendar. Booking created one event, reconciliation kept a single event, rescheduling updated that same event, and cancellation removed it. The live check used a synthetic appointment. Automated tests also cover provider failures and retries.
- The voice worker loads the selected business and requires an explicit spoken confirmation after readback. In a synthetic WebRTC call, PostgreSQL contained zero new bookings before confirmation and exactly one afterward. The synthetic booking was then cancelled. All 17 automated tests passed.
