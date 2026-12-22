"use server";

import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";
import { backendRequest, sessionCookie } from "./workspace";

type State = { error?: string; message?: string };

async function post(path: string, body: unknown, token?: string) {
  try {
    const response = await backendRequest(path, { method: "POST", body, token });
    const data = response.status === 204 ? undefined : await response.json().catch(() => undefined);
    if (response.ok) return { data };
    const detail = data?.detail;
    return {
      error: typeof detail === "string" ? detail : "Check the fields and try again.",
      status: response.status,
    };
  } catch {
    return { error: "Deskline couldn’t connect. Please try again." };
  }
}

function field(data: FormData, name: string) {
  return String(data.get(name) ?? "");
}

async function authenticate(path: string, data: FormData) {
  const body = {
    email: field(data, "email"),
    password: field(data, "password"),
    ...(path === "sign-up" ? { display_name: field(data, "name") } : {}),
  };
  const result = await post(`/api/auth/${path}`, body);
  if (result.error) return { error: result.error };
  if (typeof result.data?.session_token !== "string") return { error: "Could not start a session." };
  const proto = (await headers()).get("x-forwarded-proto");
  const secure = process.env.DESKLINE_PUBLIC_ORIGIN?.startsWith("https://") || proto === "https";
  (await cookies()).set(sessionCookie, result.data.session_token, {
    httpOnly: true, sameSite: "lax", secure, path: "/", maxAge: 60 * 60 * 24 * 7,
  });
  redirect("/dashboard");
}

export async function signIn(_state: State, data: FormData): Promise<State> {
  return authenticate("sign-in", data);
}

export async function signUp(_state: State, data: FormData): Promise<State> {
  return authenticate("sign-up", data);
}

export async function forgotPassword(_state: State, data: FormData): Promise<State> {
  const result = await post("/api/auth/forgot-password", { email: field(data, "email") });
  return result.error ? { error: result.error } : { message: result.data.message };
}

export async function resetPassword(_state: State, data: FormData): Promise<State> {
  const password = field(data, "password");
  if (password !== field(data, "confirm")) return { error: "The two passwords don’t match." };
  const result = await post("/api/auth/reset-password", { token: field(data, "token"), password });
  if (result.error) return { error: result.error };
  (await cookies()).delete(sessionCookie);
  redirect("/sign-in?reset=success");
}

export async function signOut(): Promise<void> {
  const jar = await cookies();
  const token = jar.get(sessionCookie)?.value;
  if (token) await post("/api/auth/sign-out", {}, token);
  jar.delete(sessionCookie);
  redirect("/sign-in");
}

export async function saveBusiness(_state: State, data: FormData): Promise<State> {
  const token = (await cookies()).get(sessionCookie)?.value;
  if (!token) redirect("/sign-in");
  const result = await post("/api/workspace/onboarding", {
    name: field(data, "name"),
    timezone: field(data, "timezone"),
    service: field(data, "service"),
    duration_minutes: Number(field(data, "duration")),
    slot_minutes: Number(field(data, "interval")),
    resource: field(data, "resource"),
    days: data.getAll("day").map(Number),
    opens_at: field(data, "opens"),
    closes_at: field(data, "closes"),
  }, token);
  if (result.status === 401) redirect("/sign-in");
  if (result.status === 409) redirect("/dashboard");
  if (result.error) return { error: result.error };
  redirect("/dashboard/playground?setup=complete");
}
