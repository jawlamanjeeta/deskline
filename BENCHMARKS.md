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

## Signed-in availability call · December 16, 2026

In one Chrome call with synthetic microphone input and a test business, the agent called `check_availability`, read back the business’s 10:30 a.m. opening, and played the reply over WebRTC. Chrome showed the caller and agent transcript, the completed tool call, and **5,838 ms** from detected end of caller speech to agent audio start as measured by the worker. The greeting and room setup are outside this measurement. This is one tool-assisted turn.

## Browser call conditions · December 19, 2026

The signed-in voice playground ran in Chrome on Windows with prerecorded synthetic speech sent through actual LiveKit WebRTC rooms and the configured Deepgram, Gemini, and ElevenLabs services. Each answer used a saved business FAQ. Reply latency is measured at the worker from detected end of caller speech to the start of agent audio. The interruption cutoff is measured in the caller browser from interruption audio onset to the last audible frame of the interrupted reply.

| Scenario | Observed result | Worker reply latency |
|---|---|---:|
| Interruption during directions | Stopped the old reply in 1,012 ms and answered the updated question | 2,423 ms |
| Unfinished sentence with a 5.53 s pause | Waited through the pause and answered after speech resumed | 2,414 ms |
| Background noise at nominal +8 dB speech-to-noise ratio | No false turn during noise alone. Answered correctly over noise | 2,046 ms |
| Three overlapping calls in separate businesses | All three received their own saved FAQ answer | 3,194 / 3,591 / 3,602 ms |

Before the endpointing change, the agent replied about 4.05 s into the unfinished sentence. Before the keyword schema change, Gemini's keyword arrays repeatedly failed validation and triggered retries. That three-call run also showed transport stalls and worker reply timings of 16.2–20.1 s. Only one of those three answers was confirmed by the browser test before its deadline. The causes of that transport slowdown were not isolated.

After adding explicit Gemini client shutdown, a second three-call run returned the correct answers in 2,555 / 3,019 / 3,107 ms. Its interruption test cut off the old reply in 1,323 ms and started the corrected answer in 2,023 ms. Both measured interruption cutoffs missed the 500 ms initial goal. These samples cover controlled browser calls on one machine, with one noise profile and three simultaneous sessions. They do not establish capacity across devices, accents, or telephone networks.

## Browser playback during interruptions · December 19, 2026

The browser temporarily suppresses speaker output when it detects sustained microphone audio over a speaking agent. The worker still decides when to cancel its reply and process the new turn. The Chrome test sampled the remote audio stream and the live playback element's volume at 20 ms intervals. It timed the last audible browser frame, the local volume switch, and the last incoming remote frame separately, all from interruption audio onset.

| Interruption run | Last audible browser frame | Local volume set to zero | Last incoming remote frame | Worker start of corrected reply |
|---|---:|---:|---:|---:|
| 1 | 123 ms | 165 ms | 1,084 ms | 1,928 ms |
| 2 | 118 ms | 150 ms | 1,118 ms | 2,692 ms |
| 3 | 130 ms | 148 ms | 1,295 ms | 2,181 ms |

Browser playback was suppressed within the 500 ms target on all three runs. The incoming WebRTC stream continued for roughly a second while the worker resolved the overlap. The test used a fixed synthetic speech fixture on one Chrome/Windows setup and did not measure physical speaker output or other browser and device combinations.

| Regression check | Result | Worker reply latency |
|---|---|---:|
| Unfinished sentence | Waited through a 5.52 s pause and answered after speech resumed | 2,833 ms |
| Background noise at nominal +8 dB speech-to-noise ratio | No false turn from noise alone. Answered correctly over noise | 3,017 ms |
| Noise while the agent was speaking | 2.67 s of noise caused neither local suppression nor a worker interruption | — |
| Three overlapping calls | Each caller received the correct answer for its own business | 2,858 / 3,306 / 3,557 ms |

A short spoken “okay” early in the directions reply triggered local suppression and the worker ended the original reply before finishing it. Acknowledgement handling remains a separate limitation from the browser cutoff.
