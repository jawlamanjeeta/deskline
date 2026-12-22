"use server";

import { revalidatePath } from "next/cache";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { backendRequest, sessionCookie } from "../../lib/workspace";

type State = { error?: string; saved?: string };

async function save(path: string, method: string, body: unknown, saved: string): Promise<State> {
  const token = (await cookies()).get(sessionCookie)?.value;
  if (!token) redirect("/sign-in");
  const response = await backendRequest(`/api/${path}`, { token, method, body }).catch(() => null);
  if (response?.status === 401) redirect("/sign-in");
  if (!response?.ok) {
    const detail = (await response?.json().catch(() => null))?.detail;
    return { error: typeof detail === "string" ? detail : "Could not save. Check the fields and try again." };
  }
  revalidatePath("/dashboard", "layout");
  return { saved };
}

export async function saveProfile(_state: State, data: FormData): Promise<State> {
  return save("settings/profile", "PUT", { display_name: data.get("display_name") }, "Profile saved.");
}

export async function saveBusinessDetails(_state: State, data: FormData): Promise<State> {
  return save("settings/business", "PUT", { name: data.get("name"), timezone: data.get("timezone") }, "Business settings saved.");
}

export async function saveNotifications(_state: State, data: FormData): Promise<State> {
  return save("settings/notifications", "PUT", {
    notify_appointments: data.has("notify_appointments"), notify_call_failures: data.has("notify_call_failures"),
  }, "Notification preferences saved.");
}

export async function saveRetention(_state: State, data: FormData): Promise<State> {
  const value = data.get("retention_days");
  if (value !== "keep" && value !== "7" && value !== "30" && value !== "90") return { error: "Choose a retention period." };
  return save("settings/transcript-retention", "PUT", {
    retention_days: value === "keep" ? null : Number(value), confirm_expiry: data.has("confirm_expiry"),
  }, "Transcript retention saved.");
}

export async function updatePassword(_state: State, data: FormData): Promise<State> {
  if (data.get("new_password") !== data.get("confirm")) return { error: "The new passwords don’t match." };
  const result = await save("auth/change-password", "POST", {
    current_password: data.get("current_password"), new_password: data.get("new_password"),
  }, "Password changed.");
  if (result.error) return result;
  (await cookies()).delete(sessionCookie);
  redirect("/sign-in?reset=success");
}

export async function signOutOtherSessions(): Promise<State> {
  return save("auth/sign-out-other-sessions", "POST", undefined, "Other sessions signed out.");
}
