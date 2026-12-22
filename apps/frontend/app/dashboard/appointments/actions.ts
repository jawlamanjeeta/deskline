"use server";

import { revalidatePath } from "next/cache";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { backendRequest, sessionCookie } from "../../lib/workspace";
import { schedulePath, type Slot } from "./schedule";

type SlotResult = { error?: string; slots?: Slot[]; day?: string; service?: string };
type MutationResult = { error?: string; message?: string; day?: string };

const field = (form: FormData, key: string) => String(form.get(key) ?? "");
const validReference = (reference: string) => /^[0-9a-f]{16}$/i.test(reference);

async function request(path: string, options: {
  method?: string; body?: unknown; requestKey?: string;
} = {}) {
  const token = (await cookies()).get(sessionCookie)?.value;
  if (!token) return { error: "Sign in again to manage appointments.", status: 401 };
  try {
    const response = await backendRequest(path, { ...options, token });
    const data = await response.json().catch(() => null);
    return response.ok ? { data } : {
      status: response.status,
      error: typeof data?.detail === "string" ? data.detail : "Check the appointment details and try again.",
    };
  } catch {
    return { error: "Could not reach Deskline. Please try again." };
  }
}

export async function findSlots(_state: SlotResult, form: FormData): Promise<SlotResult> {
  const day = field(form, "day");
  const service = field(form, "service");
  const moving = field(form, "reference");
  const params = new URLSearchParams({ day, service });
  if (moving) {
    if (!validReference(moving)) return { error: "Invalid appointment reference." };
    params.set("moving", moving);
  }
  const result = await request(`/api/availability?${params}`);
  if (result.status === 401) redirect("/sign-in");
  return { day, service, slots: result.data?.slots, error: result.error };
}

export async function saveAppointment(_state: MutationResult, form: FormData): Promise<MutationResult> {
  const reference = field(form, "reference");
  if (reference && !validReference(reference)) return { error: "Invalid appointment reference." };
  const slot = field(form, "slot");
  const separator = slot.indexOf("|");
  if (separator < 1) return { error: "Select an available time." };
  const requestKey = field(form, "requestKey");
  if (!requestKey) return { error: "Reopen the appointment form and try again." };
  const body = {
    confirmed: true, resource: slot.slice(0, separator), starts_at: slot.slice(separator + 1),
    ...(!reference ? { service: field(form, "service"), customer_name: field(form, "customer") } : {}),
  };
  const result = await request(reference ? `/api/appointments/${reference}` : "/api/appointments", {
    method: reference ? "PATCH" : "POST", body, requestKey,
  });
  if (result.status === 401) redirect("/sign-in");
  if (result.error) return { error: result.error };
  revalidatePath(schedulePath);
  return {
    message: reference ? "Appointment rescheduled." : "Appointment booked.",
    day: result.data.starts_at.slice(0, 10),
  };
}

export async function cancelAppointment(_state: MutationResult, form: FormData): Promise<MutationResult> {
  const reference = field(form, "reference");
  const requestKey = field(form, "requestKey");
  if (!validReference(reference) || !requestKey) return { error: "Reopen the appointment and try again." };
  const result = await request(`/api/appointments/${reference}`, {
    method: "DELETE", body: { confirmed: true }, requestKey,
  });
  if (result.status === 401) redirect("/sign-in");
  if (result.error) return { error: result.error };
  revalidatePath(schedulePath);
  return { message: "Appointment cancelled.", day: result.data.starts_at.slice(0, 10) };
}
