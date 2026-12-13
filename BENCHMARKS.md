# Deskline benchmarks

## Initial browser voice benchmark · December 13, 2026

One browser WebRTC room on the local Windows playground, with a LiveKit worker registered in India South. The voice pipeline used Deepgram Nova-3, Gemini 3.5 Flash-Lite, and ElevenLabs Flash v2.5 with the premade Bella voice.

| Measurement | Result |
|---|---:|
| Timed replies | 6 |
| Fastest | 1.264 s |
| Median | 1.611 s |
| P95 (nearest rank) | 2.550 s |

The six `voice_reply` timings in order were `1583, 1638, 1733, 2550, 1264, 1583 ms`. LiveKit's SDK computed the time from the end of the caller's speech to the start of reply playback at the agent. The greeting and cold startup were excluded. Six samples make the p95 equal to the slowest timed reply. The final sample was logged just after the caller disconnected and measures reply onset only. Caller-side playback timing and the total number of spoken attempts remain unmeasured.

The median was above the 1.5 s initial target. The observed p95 was below the 3.0 s initial target for simple turns. Earlier attempts failed during Gemini plugin registration and ElevenLabs synthesis and produced no audible-response measurement. The benchmark used audio after both fixes.

For a repeat run, ask 10 short questions after the greeting, wait for each spoken reply, and note any unanswered turns. Record the browser, device, connection type, provider settings, and sample count. Record cold startup, acknowledgements, and tool completion separately.
