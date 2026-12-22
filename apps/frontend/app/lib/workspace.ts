import "server-only";
import { cache } from "react";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";

export const sessionCookie = "deskline_session";

export type Business = {
  name: string;
  timezone: string;
  slot_minutes: number;
  resources: string[];
  services: { slug: string; name: string; duration_minutes: number }[];
  hours: { weekday: number; opens_at: string; closes_at: string }[];
};

type Workspace = {
  account: { name: string; email: string };
  business: Business | null;
};

export async function backendRequest(path: string, { method = "GET", body, token, requestKey }: {
  method?: string;
  body?: unknown;
  token?: string;
  requestKey?: string;
} = {}) {
  const base = process.env.DESKLINE_BACKEND_URL || "http://127.0.0.1:8000";
  return fetch(new URL(path, base), {
    method,
    cache: "no-store",
    signal: AbortSignal.timeout(8000),
    headers: {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(requestKey ? { "Idempotency-Key": requestKey } : {}),
      ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
    },
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  });
}

export const getWorkspace = cache(async (): Promise<Workspace | null> => {
  const token = (await cookies()).get(sessionCookie)?.value;
  if (!token) return null;
  const response = await backendRequest("/api/workspace", { token });
  if (response.status === 401) return null;
  if (!response.ok) throw new Error("Could not load the business workspace.");
  return response.json();
});

export async function requireWorkspace() {
  const workspace = await getWorkspace();
  if (!workspace) redirect("/sign-in");
  return workspace;
}
