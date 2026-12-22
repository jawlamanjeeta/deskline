"use server";

import { revalidatePath } from "next/cache";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { backendRequest, sessionCookie } from "../../lib/workspace";

type SaveState = { error?: string; savedServices?: string[] };

export async function saveAgentSettings(_state: SaveState, form: FormData): Promise<SaveState> {
  const token = (await cookies()).get(sessionCookie)?.value;
  if (!token) redirect("/sign-in");
  const services = form.getAll("service").map(String).map((slug) => ({
    slug, name: String(form.get(`name:${slug}`) ?? ""),
    duration_minutes: Number(form.get(`duration:${slug}`)),
  }));
  const hours = form.getAll("open").map(Number).map((weekday) => ({
    weekday, opens_at: form.get(`opens:${weekday}`), closes_at: form.get(`closes:${weekday}`),
  }));
  const body = { slot_minutes: Number(form.get("slot_minutes")), services, hours };

  const response = await backendRequest("/api/workspace/agent-settings", { method: "PUT", token, body }).catch(() => null);
  if (response?.status === 401) redirect("/sign-in");
  if (!response?.ok) {
    if (!response || response.status >= 500) return { error: "Deskline couldn’t save your settings. Try again." };
    const error = (await response.json().catch(() => null))?.detail;
    if (typeof error === "string") return { error };
    return { error: "Check the slot interval, service lengths, and working hours. Closing time must be after opening time." };
  }
  revalidatePath("/dashboard", "layout");
  return { savedServices: services.map(({ slug }) => slug) };
}
