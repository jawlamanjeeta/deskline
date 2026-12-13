# Deskline benchmarks

There are no recorded live voice benchmarks yet.

For the Day 1 baseline, run 10 short spoken turns from the browser. Record the browser and device, model configuration, connection type, sample size, and any failed turns. Exclude the unsolicited greeting from the latency sample. Use the worker's `voice_reply` logs for the SDK's end-to-end reply metric and report the median and p95. Record cold startup separately from repeated turns.

This SDK metric is the Day 1 baseline. Later evaluations will measure first meaningful audio at the caller, acknowledgements, and tool completion separately.
