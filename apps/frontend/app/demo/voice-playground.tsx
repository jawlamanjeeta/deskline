"use client";

import {
  LiveKitRoom,
  RoomAudioRenderer,
  StartAudio,
  useConnectionState,
  useLocalParticipant,
  useVoiceAssistant,
} from "@livekit/components-react";
import { ConnectionState, MediaDeviceFailure } from "livekit-client";
import { ArrowLeft, ArrowRight, AudioLines, Check, Mic, MicOff, Phone, PhoneOff } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { CallDetails, CallTranscript, LiveCallData, type ToolEntry, type TranscriptLine } from "./call-transcript";
import { useInterruptionPlayback } from "./use-interruption-playback";
import "./playground.css";

type VoiceCredentials = {
  server_url: string;
  participant_token: string;
};

const RECEPTIONIST_JOIN_TIMEOUT_MS = 25_000;
const demoPrompts = ["What services do you offer?", "What are your opening hours?", "Do you have any openings tomorrow?"];
const workspacePrompts = ["What services can I book?", "Do you have an opening tomorrow morning?", "I'd like to reschedule an appointment."];
const microphoneErrors = {
  [MediaDeviceFailure.PermissionDenied]: "Microphone access is blocked. Allow it in your browser’s site settings, then try again.",
  [MediaDeviceFailure.NotFound]: "No microphone was found. Connect one, then try again.",
  [MediaDeviceFailure.DeviceInUse]: "The microphone is unavailable. Close other apps or tabs using it, then try again.",
  [MediaDeviceFailure.Other]: "Could not access the microphone. Check your browser permissions and try again.",
};

function CallControls({ onEnd, onError, onTimeout }: {
  onEnd: () => void;
  onError: (message: string) => void;
  onTimeout: () => void;
}) {
  const connection = useConnectionState();
  const { state } = useVoiceAssistant();
  const { localParticipant, isMicrophoneEnabled, microphoneTrack } = useLocalParticipant();
  const suppressPlayback = useInterruptionPlayback(
    isMicrophoneEnabled ? microphoneTrack?.track?.mediaStreamTrack : undefined,
    state === "speaking",
  );
  const [toggling, setToggling] = useState(false);
  const receptionistStarted = useRef(false);
  const connected = connection === ConnectionState.Connected;
  const receptionistReady = connected && ["idle", "listening", "thinking", "speaking"].includes(state);
  useEffect(() => {
    if (receptionistReady) receptionistStarted.current = true;
    if (receptionistStarted.current) return;
    const timeout = window.setTimeout(onTimeout, RECEPTIONIST_JOIN_TIMEOUT_MS);
    return () => window.clearTimeout(timeout);
  }, [onTimeout, receptionistReady]);
  const agentStatus: Record<string, string> = {
    disconnected: "Waiting for receptionist",
    connecting: "Waiting for receptionist",
    initializing: "Waiting for receptionist",
    idle: "Ready",
    listening: "Listening",
    thinking: "Thinking",
    speaking: "Speaking",
  };
  const status = connected
    ? (agentStatus[state] ?? "Ready")
    : connection === ConnectionState.Reconnecting ? "Reconnecting" : "Connecting";

  async function toggleMicrophone() {
    setToggling(true);
    try {
      await localParticipant.setMicrophoneEnabled(!isMicrophoneEnabled);
      onError("");
    } catch {
      onError("Could not change the microphone. Check browser permissions.");
    } finally {
      setToggling(false);
    }
  }

  return (
    <>
      <p className="status" data-live={receptionistReady} role="status">
        <span className="status-dot" aria-hidden="true" />
        {status}
      </p>
      <p className="mic-status" role="status">
        {isMicrophoneEnabled ? <Mic size={16} aria-hidden="true" /> : <MicOff size={16} aria-hidden="true" />}
        {isMicrophoneEnabled ? "Microphone on" : connected ? "Microphone muted" : "Microphone off"}
      </p>
      <div className="actions active-actions">
        <button type="button" className="secondary" disabled={!connected || toggling} onClick={toggleMicrophone}>
          {isMicrophoneEnabled ? <MicOff size={17} aria-hidden="true" /> : <Mic size={17} aria-hidden="true" />}
          {toggling ? "Updating microphone…" : isMicrophoneEnabled ? "Mute microphone" : "Unmute microphone"}
        </button>
        <button type="button" className="danger" onClick={onEnd}>
          <PhoneOff size={17} aria-hidden="true" /> End call
        </button>
      </div>
      <StartAudio label="Enable speaker audio" className="audio-button secondary" />
      <RoomAudioRenderer volume={suppressPlayback ? 0 : 1} />
    </>
  );
}

export default function VoicePlayground({ businessName, firstCall = false }: { businessName?: string; firstCall?: boolean }) {
  const [credentials, setCredentials] = useState<VoiceCredentials | null>(null);
  const [starting, setStarting] = useState(false);
  const [transcriptConsent, setTranscriptConsent] = useState(false);
  const [error, setError] = useState("");
  const [transcript, setTranscript] = useState<TranscriptLine[]>([]);
  const [latency, setLatency] = useState<number | null>(null);
  const [tools, setTools] = useState<ToolEntry[]>([]);
  const [hasEnded, setHasEnded] = useState(false);
  const startButton = useRef<HTMLButtonElement>(null);
  const consentInput = useRef<HTMLInputElement>(null);
  const activeCredentials = useRef<VoiceCredentials | null>(null);
  const closeConnection = useCallback(() => {
    if (!credentials || activeCredentials.current !== credentials) return false;
    activeCredentials.current = null;
    setCredentials(null);
    return true;
  }, [credentials]);
  const endCall = useCallback(() => {
    if (closeConnection()) setHasEnded(true);
  }, [closeConnection]);
  const handleConnectionError = useCallback((cause: Error) => {
    if (!closeConnection()) return;
    const failure = MediaDeviceFailure.getFailure(cause);
    setError((previous) => failure && failure !== MediaDeviceFailure.Other
      ? microphoneErrors[failure] : previous || "The call could not connect. Check your connection and try again.");
  }, [closeConnection]);
  const handleMediaFailure = useCallback((failure?: MediaDeviceFailure, kind?: MediaDeviceKind) => {
    if (credentials && activeCredentials.current === credentials && (!kind || kind === "audioinput")) {
      setError(microphoneErrors[failure ?? MediaDeviceFailure.Other]);
    }
  }, [credentials]);
  const addTool = useCallback((tool: Omit<ToolEntry, "id">) => {
    setTools((previous) => [{ id: (previous[0]?.id ?? 0) + 1, ...tool }, ...previous.slice(0, 49)]);
  }, []);
  const handleJoinTimeout = useCallback(() => {
    if (closeConnection()) setError("The receptionist could not connect in time. Start a new call to try again.");
  }, [closeConnection]);
  useEffect(() => {
    if (!credentials && hasEnded) (businessName ? consentInput : startButton).current?.focus({ preventScroll: true });
  }, [credentials, hasEnded, businessName]);

  async function startCall() {
    if (businessName && !transcriptConsent) return;
    setStarting(true);
    setError("");
    try {
      const response = await fetch(businessName ? "/api/workspace/voice" : "/api/voice/token", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(businessName ? { save_transcript: transcriptConsent } : {}),
      });
      const result = await response.json().catch(() => null);
      if (!response.ok) {
        throw new Error(result?.detail ?? "The voice API is unavailable. Check that it is running.");
      }
      setTranscript([]);
      setTools([]);
      setLatency(null);
      setHasEnded(false);
      const nextCall = result as VoiceCredentials;
      activeCredentials.current = nextCall;
      setCredentials(nextCall);
      setTranscriptConsent(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not start the call.");
    } finally {
      setStarting(false);
    }
  }

  const Wrapper = businessName ? "div" : "main";
  const callerLine = transcript.findIndex((line) => line.speaker === "You");
  const testComplete = hasEnded && callerLine >= 0 && transcript.slice(callerLine + 1).some((line) => line.speaker === "Deskline");
  return (
    <Wrapper className={businessName ? "voice-playground workspace-voice" : "voice-playground"}>
      {!businessName && <header className="voice-brand">
        <Link href="/" aria-label="Deskline home"><span><AudioLines size={21} aria-hidden="true" /></span>Deskline</Link>
        <Link href="/" className="back-link"><ArrowLeft size={16} aria-hidden="true" /> Back to home</Link>
      </header>}
      <section aria-labelledby="voice-heading">
        <header className="voice-heading">
          <h1 id="voice-heading">{businessName ? "Voice playground" : "Live voice demo"}</h1>
          <p className="intro">{businessName
            ? <>Test the receptionist for <strong>{businessName}</strong>. Confirmed appointment changes update this workspace’s schedule.</>
            : "Talk with Deskline in your browser and follow the conversation as it happens."}</p>
        </header>
        {firstCall && <aside className="first-call" aria-labelledby="first-call-heading">
          <span className="first-call-icon">{testComplete ? <Check size={23} aria-hidden="true" /> : <Mic size={22} aria-hidden="true" />}</span>
          <div>
            <h2 id="first-call-heading">{testComplete ? "First test call complete" : "Place your first test call"}</h2>
            <p>{testComplete
              ? "Your receptionist heard you and replied. You can review this call in Conversations."
              : <>Give transcript consent and start the call. After the greeting, ask <q>What services can I book?</q></>}</p>
          </div>
          <Link href="/dashboard">Go to overview <ArrowRight size={17} aria-hidden="true" /></Link>
        </aside>}
        <div className="voice-layout">
          <section className="call-card control-card" aria-labelledby="call-controls-heading">
            <h2 id="call-controls-heading">Call controls</h2>
            {credentials ? (
              <LiveKitRoom serverUrl={credentials.server_url} token={credentials.participant_token}
                connect audio onDisconnected={endCall} onError={handleConnectionError} onMediaDeviceFailure={handleMediaFailure}>
                <CallControls onEnd={endCall} onError={setError} onTimeout={handleJoinTimeout} />
                <LiveCallData onTranscript={setTranscript} onLatency={setLatency} onTool={addTool} onError={setError} />
              </LiveKitRoom>
            ) : (
              <>
                <p className="status" role="status"><span className="status-dot" aria-hidden="true" />
                  {starting ? "Starting call" : hasEnded ? "Call ended" : "Ready to call"}
                </p>
                <p className="control-hint">Allow microphone access when your browser asks.</p>
                {businessName && <label className="transcript-consent">
                  <input ref={consentInput} type="checkbox" checked={transcriptConsent} disabled={starting}
                    onChange={(event) => setTranscriptConsent(event.target.checked)} />
                  <span>I agree to save the text transcript and tool activity to this business’s <Link href="/dashboard/conversations">conversation history</Link>.</span>
                </label>}
                <button ref={startButton} type="button" className="primary start-call" disabled={starting || (!!businessName && !transcriptConsent)} onClick={startCall}>
                  <Phone size={18} aria-hidden="true" /> {starting ? "Starting…" : "Start call"}
                </button>
              </>
            )}
            {error && <p className="error" role="alert">{error}</p>}
          </section>

          <div className="call-main">
            <CallTranscript transcript={transcript} active={!!credentials} hasEnded={hasEnded} />
            {businessName && <CallDetails tools={tools} latency={latency} />}
          </div>

          <aside className="call-card prompt-card" aria-labelledby="starter-heading">
            <h2 id="starter-heading">Starter prompts</h2>
            <p>Say one of these after the greeting.</p>
            <ul>{(businessName ? workspacePrompts : demoPrompts).map((prompt) => <li key={prompt}><q>{prompt}</q></li>)}</ul>
          </aside>
        </div>
      </section>
    </Wrapper>
  );
}
