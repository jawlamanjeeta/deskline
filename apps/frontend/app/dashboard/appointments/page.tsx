import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { backendRequest, requireWorkspace, sessionCookie } from "../../lib/workspace";
import { adjacentMonth, localDate, type Appointment } from "./schedule";
import Appointments from "./appointments";

export const metadata = { title: "Appointments | Deskline" };

export default async function AppointmentsPage(
  { searchParams }: { searchParams: Promise<{ month?: string; day?: string; action?: string }> }
) {
  const { business } = await requireWorkspace();
  if (!business) redirect("/onboarding");
  const today = localDate(business.timezone);
  const query = await searchParams;
  const month = typeof query.month === "string" && /^20\d{2}-(0[1-9]|1[0-2])$/.test(query.month)
    ? query.month : today.slice(0, 7);
  const monthStart = `${month}-01`;
  const monthEnd = `${adjacentMonth(month, 1)}-01`;
  const day = typeof query.day === "string" && /^20\d{2}-\d{2}-\d{2}$/.test(query.day)
    && query.day.startsWith(`${month}-`)
    && Number(query.day.slice(-2)) >= 1
    && Number(query.day.slice(-2)) <= new Date(Date.parse(`${monthEnd}T00:00:00Z`) - 86400000).getUTCDate()
    ? query.day : today.startsWith(`${month}-`) ? today : monthStart;
  const params = new URLSearchParams({ start: monthStart, end: monthEnd });
  const token = (await cookies()).get(sessionCookie)?.value;
  const response = await backendRequest(`/api/appointments?${params}`, { token });
  if (response.status === 401) redirect("/sign-in");
  if (!response.ok) throw new Error("Could not load appointments.");
  const data: { appointments: Appointment[]; calendar_configured: boolean } = await response.json();
  const openBooking = query.action === "book";
  return <Appointments openBooking={openBooking} data={data} month={month} day={day} today={today}
    zone={business.timezone} services={business.services} />;
}
