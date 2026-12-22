"use client";

import { useDataChannel, useLocalParticipant, useTranscriptions } from "@livekit/components-react";
import { ChevronDown, MessagesSquare } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

export type TranscriptLine = { id: string; speaker: "You" | "Deskline"; text: string };
export type ToolEntry = { id: number; name: string; status: "finished" | "failed" };
const decoder = new TextDecoder();

export function CallTranscript({ transcript, active, hasEnded }: {
  transcript: TranscriptLine[];
  active: boolean;
  hasEnded: boolean;
}) {
  const list = useRef<HTMLOListElement>(null);
  const [followLatest, setFollowLatest] = useState(true);

  useEffect(() => {
    if (followLatest && list.current) list.current.scrollTop = list.current.scrollHeight;
  }, [transcript, followLatest]);

  return (
    <section className="call-card call-transcript" aria-labelledby="call-transcript-heading">
      <header className="transcript-heading">
        <h2 id="call-transcript-heading">{hasEnded ? "Call transcript" : "Live transcript"}</h2>
        {active && !followLatest && <button type="button" className="jump" onClick={() => setFollowLatest(true)}>
          Latest <ChevronDown size={15} aria-hidden="true" />
        </button>}
      </header>
      {transcript.length ? (
        <ol ref={list} aria-label="Transcript" tabIndex={0} onScroll={({ currentTarget }) => {
          setFollowLatest(currentTarget.scrollHeight - currentTarget.scrollTop - currentTarget.clientHeight < 48);
        }}>
          {transcript.map((line) => <li key={line.id} data-speaker={line.speaker}>
            <strong>{line.speaker}</strong><p>{line.text}</p>
          </li>)}
        </ol>
      ) : (
        <div className="transcript-empty">
          <span><MessagesSquare size={24} aria-hidden="true" /></span>
          <p>{active ? "Waiting for the conversation to begin." : hasEnded ? "This call ended before any speech was transcribed." : "Start a call to see the conversation here."}</p>
        </div>
      )}
    </section>
  );
}

export function CallDetails({ tools, latency }: { tools: ToolEntry[]; latency: number | null }) {
  return (
    <details className="call-card call-details">
      <summary>Call details <ChevronDown size={17} aria-hidden="true" /></summary>
      <div className="diagnostics">
        <section aria-labelledby="call-latency-heading">
          <h3 id="call-latency-heading">Latest reply latency</h3>
          <p className="call-latency">{latency === null ? "No reply measured yet" : `${latency} ms`}</p>
          <p>From the end of your speech to the start of agent audio.</p>
        </section>
        <section aria-labelledby="call-tools-heading">
          <h3 id="call-tools-heading">Tool activity</h3>
          {tools.length ? <ul aria-label="Tool activity">
            {tools.map((tool) => <li key={tool.id}>
              <span>{tool.name.replaceAll("_", " ")}</span>
              <span className="tool-status" data-status={tool.status}>{tool.status === "failed" ? "Failed" : "Finished"}</span>
            </li>)}
          </ul> : <p>No tool calls yet.</p>}
        </section>
      </div>
    </details>
  );
}

export function LiveCallData({ onTranscript, onLatency, onTool, onError }: {
  onTranscript: (transcript: TranscriptLine[]) => void;
  onLatency: (latency: number) => void;
  onTool: (tool: Omit<ToolEntry, "id">) => void;
  onError: (message: string) => void;
}) {
  const { localParticipant, microphoneTrack } = useLocalParticipant();
  const microphone = microphoneTrack?.trackSid;
  const caller = localParticipant.identity;
  const transcriptions = useTranscriptions();
  const transcript = useMemo<TranscriptLine[]>(() => transcriptions.filter(({ text }) => text.trim()).slice(-100).map((line) => ({
    id: line.streamInfo.id,
    speaker: line.participantInfo.identity === caller ||
      (microphone && line.streamInfo.attributes?.["lk.transcribed_track_id"] === microphone) ? "You" : "Deskline",
    text: line.text,
  })), [transcriptions, caller, microphone]);

  useEffect(() => {
    if (transcript.length) onTranscript(transcript);
  }, [onTranscript, transcript]);

  useDataChannel("deskline.playground", ({ payload }) => {
    let event;
    try {
      event = JSON.parse(decoder.decode(payload));
    } catch {
      return;
    }
    if (!event || typeof event !== "object") return;
    if (event.kind === "latency" && typeof event.ms === "number" && event.ms >= 0 && Number.isFinite(event.ms)) {
      onLatency(event.ms);
    } else if (event.kind === "tool" && typeof event.name === "string" && /^(?:[a-z_]{1,64})$/.test(event.name)
      && (event.status === "finished" || event.status === "failed")) {
      onTool({ name: event.name, status: event.status });
    } else if (event.kind === "error") {
      onError("Deskline could not load this business’s booking settings. Please try again.");
    }
  });

  return null;
}
