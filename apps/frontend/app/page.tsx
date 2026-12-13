"use client";

import {
  LiveKitRoom,
  RoomAudioRenderer,
  StartAudio,
  useConnectionState,
  useLocalParticipant,
  useVoiceAssistant,
} from "@livekit/components-react";
import { ConnectionState } from "livekit-client";
import { useState } from "react";

type VoiceCredentials = {
  server_url: string;
  participant_token: string;
};

function CallControls({ onEnd, onError }: { onEnd: () => void; onError: (message: string) => void }) {
  const connection = useConnectionState();
  const { state } = useVoiceAssistant();
  const { localParticipant, isMicrophoneEnabled } = useLocalParticipant();
  const [toggling, setToggling] = useState(false);
  const connected = connection === ConnectionState.Connected;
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
      <p className="status" role="status">
        <span className={connected ? "status-dot active" : "status-dot"} />
        {status}
      </p>
      <div className="actions">
        <button className="secondary" disabled={!connected || toggling} onClick={toggleMicrophone}>
          {isMicrophoneEnabled ? "Mute microphone" : "Unmute microphone"}
        </button>
        <button className="danger" onClick={onEnd}>End call</button>
      </div>
      <StartAudio label="Enable call audio" className="audio-button secondary" />
      <RoomAudioRenderer />
    </>
  );
}

export default function VoicePlayground() {
  const [credentials, setCredentials] = useState<VoiceCredentials | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");

  async function startCall() {
    setStarting(true);
    setError("");
    try {
      const response = await fetch("/api/voice/token", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      const result = await response.json().catch(() => null);
      if (!response.ok) {
        throw new Error(result?.detail ?? "The voice API is unavailable. Check that it is running.");
      }
      setCredentials(result as VoiceCredentials);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not start the call.");
    } finally {
      setStarting(false);
    }
  }

  return (
    <main className="shell">
      <header className="brand">Deskline</header>
      <section className="panel" aria-labelledby="heading">
        <h1 id="heading">Voice playground</h1>
        <p className="intro">Start a call and speak to the receptionist using your microphone.</p>
        {credentials ? (
          <LiveKitRoom
            serverUrl={credentials.server_url}
            token={credentials.participant_token}
            connect
            audio
            onDisconnected={() => setCredentials(null)}
            onError={() => {
              setCredentials(null);
              setError("The call could not connect. Check your connection and try again.");
            }}
            onMediaDeviceFailure={() => setError("Microphone access failed. Check browser permissions.")}
          >
            <CallControls onEnd={() => setCredentials(null)} onError={setError} />
          </LiveKitRoom>
        ) : (
          <>
            <p className="status" role="status">
              <span className="status-dot" />
              {starting ? "Starting call" : "Ready to call"}
            </p>
            <button className="primary" disabled={starting} onClick={startCall}>Start call</button>
          </>
        )}
        {error && <p className="error" role="alert">{error}</p>}
      </section>
    </main>
  );
}
