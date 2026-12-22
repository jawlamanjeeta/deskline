import "server-only";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { backendRequest, sessionCookie } from "../../lib/workspace";

export type Call = {
  id: string;
  started_at: string;
  ended_at: string;
  status: "completed" | "failed" | "interrupted";
};

export type CallDetails = Call & {
  transcript_truncated: boolean;
  transcript_expired: boolean;
  tool_log_truncated: boolean;
  messages: { position: number; recorded_at: string; role: "user" | "assistant"; content: string; interrupted: boolean }[];
  tools: { position: number; recorded_at: string; name: string; status: "finished" | "failed" }[];
};

export async function requestHistory(path: string) {
  const token = (await cookies()).get(sessionCookie)?.value;
  const response = await backendRequest(path, { token });
  if (response.status === 401) redirect("/sign-in");
  return response;
}

export function callTime(value: string, timeZone: string, timeOnly = false) {
  return new Intl.DateTimeFormat("en", timeOnly
    ? { timeZone, timeStyle: "medium" }
    : { timeZone, dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
}

export function callDuration(call: Call) {
  const seconds = Math.max(0, Math.round((Date.parse(call.ended_at) - Date.parse(call.started_at)) / 1000));
  const minutes = Math.floor(seconds / 60);
  return minutes ? `${minutes}m ${seconds % 60}s` : `${seconds}s`;
}

export const callStatuses: Record<Call["status"], string> = {
  completed: "Ended", failed: "Failed", interrupted: "Interrupted",
};
