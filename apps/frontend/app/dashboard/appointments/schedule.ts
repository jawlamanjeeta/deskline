export const schedulePath = "/dashboard/appointments";

export type Appointment = {
  reference: string;
  customer_name: string;
  service: string;
  service_name: string;
  resource: string;
  resource_name: string;
  starts_at: string;
  ends_at: string;
  status: "booked" | "cancelled";
  calendar_status: "pending" | "synced" | "retrying";
};

export type Slot = { resource: string; resource_name: string; starts_at: string; ends_at: string };
export type Service = { slug: string; name: string; duration_minutes: number };

export function localDate(zone: string) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit",
  }).formatToParts();
  const value = (key: string) => parts.find((part) => part.type === key)?.value;
  return `${value("year")}-${value("month")}-${value("day")}`;
}

export function adjacentMonth(month: string, delta: number) {
  const date = new Date(`${month}-01T00:00:00Z`);
  date.setUTCMonth(date.getUTCMonth() + delta);
  return date.toISOString().slice(0, 7);
}

export function nextDay(day: string) {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + 1);
  return date.toISOString().slice(0, 10);
}

export function formatDay(day: string, options: Intl.DateTimeFormatOptions) {
  return new Intl.DateTimeFormat("en", { ...options, timeZone: "UTC" }).format(new Date(`${day}T00:00:00Z`));
}

export function formatTime(value: string, zone: string) {
  return new Intl.DateTimeFormat("en", { timeZone: zone, hour: "numeric", minute: "2-digit" }).format(new Date(value));
}

export function scheduleHref(month: string, day?: string) {
  return `${schedulePath}?${new URLSearchParams(day ? { month, day } : { month })}`;
}
