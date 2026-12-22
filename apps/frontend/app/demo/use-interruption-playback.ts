import { useEffect, useRef, useState } from "react";

const SAMPLE_INTERVAL_MS = 20;
const SPEECH_LEVEL = 0.06;
const ATTACK_MS = 40;
// Keep playback quiet across short gaps between words while the worker resolves the overlap.
const RELEASE_MS = 820;

/** Suppress local playback during overlap while the worker decides whether to interrupt. */
export function useInterruptionPlayback(microphone: MediaStreamTrack | undefined, agentSpeaking: boolean) {
  const [suppressPlayback, setSuppressPlayback] = useState(false);
  const speaking = useRef(agentSpeaking);

  useEffect(() => {
    speaking.current = agentSpeaking;
  }, [agentSpeaking]);

  useEffect(() => {
    if (!microphone || typeof AudioContext === "undefined") return;

    const context = new AudioContext();
    const input = context.createMediaStreamSource(new MediaStream([microphone]));
    const analyser = context.createAnalyser();
    analyser.fftSize = 1024;
    input.connect(analyser);
    const samples = new Float32Array(analyser.fftSize);
    let speechSince: number | undefined;
    let suppressUntil = 0;
    let wasSpeaking = false;
    let suppressed = false;

    void context.resume().catch(() => undefined);
    const timer = window.setInterval(() => {
      const now = performance.now();
      if (speaking.current && !wasSpeaking) suppressUntil = 0;
      wasSpeaking = speaking.current;

      analyser.getFloatTimeDomainData(samples);
      let energy = 0;
      for (const sample of samples) energy += sample * sample;
      const strongInput = energy / samples.length >= SPEECH_LEVEL ** 2;
      if (speaking.current && strongInput) {
        speechSince ??= now;
        if (now - speechSince >= ATTACK_MS) suppressUntil = now + RELEASE_MS;
      } else {
        speechSince = undefined;
      }

      const shouldSuppress = now < suppressUntil;
      if (shouldSuppress !== suppressed) {
        suppressed = shouldSuppress;
        setSuppressPlayback(shouldSuppress);
      }
    }, SAMPLE_INTERVAL_MS);

    return () => {
      window.clearInterval(timer);
      input.disconnect();
      void context.close();
      if (suppressed) setSuppressPlayback(false);
    };
  }, [microphone]);

  return suppressPlayback;
}
