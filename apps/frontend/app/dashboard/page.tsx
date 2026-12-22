import { ArrowRight, AudioLines, CalendarDays, CalendarPlus, Settings2 } from "lucide-react";
import Link from "next/link";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { backendRequest, requireWorkspace, sessionCookie } from "../lib/workspace";
import { latency, rate, type Metrics } from "./analytics/metrics";
import { formatDay, formatTime, localDate, nextDay, scheduleHref, type Appointment } from "./appointments/schedule";
import { callDuration, callStatuses, callTime, type Call } from "./conversations/history";
import styles from "./overview.module.css";

export const metadata = { title: "Business overview | Deskline" };

const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const statuses = {
  healthy: { title: "Online", text: "The voice worker is responding." },
  unhealthy: { title: "Needs attention", text: "The voice worker reports a problem. Try a test call before relying on it." },
  unreachable: { title: "Unreachable", text: "Deskline could not reach the voice worker." },
  unchecked: { title: "Status unavailable", text: "Deskline could not verify the worker’s status." },
};

type Upcoming = { reference: string; customer_name: string; service_name: string; starts_at: string };
type VoiceStatus = { status: keyof typeof statuses; checked_at: string | null };

async function load<T>(path: string, token: string): Promise<T | null> {
  const response = await backendRequest(path, { token }).catch(() => null);
  if (response?.status === 401) redirect("/sign-in");
  return response?.ok ? response.json().catch(() => null) : null;
}

export default async function DashboardPage() {
  const { business } = await requireWorkspace();
  if (!business) redirect("/onboarding");
  const token = (await cookies()).get(sessionCookie)?.value;
  if (!token) redirect("/sign-in");
  const today = localDate(business.timezone);
  const todaySchedule = scheduleHref(today.slice(0, 7), today);
  const range = new URLSearchParams({ start: today, end: nextDay(today) });
  const [analytics, recent, upcoming, voice, daily] = await Promise.all([
    load<{ summary: Metrics }>("/api/analytics?days=7", token),
    load<{ conversations: Call[] }>("/api/conversations?limit=5", token),
    load<{ appointments: Upcoming[] }>("/api/appointments/upcoming", token),
    load<VoiceStatus>("/api/voice/status", token),
    load<{ appointments: Appointment[] }>(`/api/appointments?${range}`, token),
  ]);
  const summary = analytics?.summary;
  const state = voice?.status ?? "unchecked";
  const status = statuses[state];
  const todayAppointments = daily?.appointments.filter(({ status }) => status === "booked");

  return (
    <section className={styles.page} aria-labelledby="overview-heading">
      <header className={styles.pageHeading}>
        <h1 id="overview-heading">Overview</h1>
        <p className={styles.lead}><time dateTime={today}>{formatDay(today, { weekday: "long", month: "long", day: "numeric" })}</time> <span aria-hidden="true">·</span> {business.timezone.replaceAll("_", " ")}</p>
      </header>

      <nav className={styles.actions} aria-label="Quick actions">
        <Link href="/dashboard/playground"><AudioLines size={18} aria-hidden="true" /> Test receptionist</Link>
        <Link href="/dashboard/appointments?action=book"><CalendarPlus size={18} aria-hidden="true" /> New appointment</Link>
        <Link href="/dashboard/agent-settings"><Settings2 size={18} aria-hidden="true" /> Agent settings</Link>
      </nav>

      <div className={styles.topGrid}>
        <section className={`${styles.panel} ${styles.worker}`} aria-labelledby="agent-heading">
          <header className={styles.panelHeading}><h2 id="agent-heading">Agent status</h2><span className={styles.workerIcon}><AudioLines size={21} aria-hidden="true" /></span></header>
          <p className={styles.health} data-state={state}><span aria-hidden="true" />{status.title}</p>
          <p className={styles.lead}>{status.text}</p>
          {voice?.checked_at && <p className={styles.checked}>Checked <time dateTime={voice.checked_at}>{callTime(voice.checked_at, business.timezone, true)}</time></p>}
        </section>

        <section className={styles.panel} aria-labelledby="today-heading">
          <header className={styles.panelHeading}>
            <div>
              <h2 id="today-heading">Today’s appointments</h2>
              {!!todayAppointments?.length && <p>{todayAppointments.length} {todayAppointments.length === 1 ? "appointment" : "appointments"} scheduled</p>}
            </div>
            <Link href={todaySchedule}>View today’s schedule <ArrowRight size={15} aria-hidden="true" /></Link>
          </header>
          {todayAppointments?.length ? <ul className={styles.agenda} aria-label="Today's appointment list">
            {todayAppointments.slice(0, 5).map((appointment) => (
              <li key={appointment.reference}>
                <time dateTime={appointment.starts_at}>{formatTime(appointment.starts_at, business.timezone)}</time>
                <div><strong>{appointment.customer_name}</strong><small>{appointment.service_name} · {appointment.resource_name}</small></div>
              </li>
            ))}
          </ul> : <div className={styles.scheduleEmpty}>
            <CalendarDays size={21} aria-hidden="true" />
            <p>{todayAppointments ? "No appointments on the schedule today." : "Today’s appointments are temporarily unavailable."}</p>
          </div>}
          {todayAppointments && todayAppointments.length > 5 && <p className={styles.checked}>Showing the first 5 appointments.</p>}
        </section>

      </div>

      <section className={styles.panel} aria-labelledby="performance-heading">
        <header className={styles.panelHeading}>
          <div><h2 id="performance-heading">Performance summary</h2><p>Last 7 days</p></div>
          <Link href="/dashboard/analytics">View analytics</Link>
        </header>
        {summary ? <dl className={styles.metrics}>
          <div><dt>Saved calls</dt><dd>{summary.calls}<small>{summary.ended} ended · {summary.failed} failed · {summary.interrupted} interrupted</small></dd></div>
          <div><dt>Median reply latency</dt><dd>{latency(summary.median_ms)}<small>{summary.replies ? `${summary.replies} measured ${summary.replies === 1 ? "reply" : "replies"}` : "No measured replies"}</small></dd></div>
          <div><dt>Appointment completion</dt><dd>{rate(summary)}<small>{summary.tasks ? `${summary.completed_tasks} of ${summary.tasks} confirmed actions` : "No confirmed actions"}</small></dd></div>
        </dl> : <p className={styles.empty}>Performance data is temporarily unavailable.</p>}
      </section>

      <div className={styles.activityGrid}>
        <section className={styles.panel} aria-labelledby="recent-heading">
          <header className={styles.panelHeading}><h2 id="recent-heading">Recent conversations</h2><Link href="/dashboard/conversations">View history</Link></header>
          {recent?.conversations.length ? <ul className={styles.rows}>{recent.conversations.map((call) => (
            <li key={call.id}><Link href={`/dashboard/conversations/${call.id}`} prefetch={false}>
              <div><time dateTime={call.started_at}>{callTime(call.started_at, business.timezone)}</time><small>{callDuration(call)}</small></div>
              <span className={styles.badge} data-state={call.status}>{callStatuses[call.status]}</span>
            </Link></li>
          ))}</ul> : <p className={styles.empty}>{recent ? "No saved calls yet." : "Conversation history is temporarily unavailable."}</p>}
        </section>
        <section className={styles.panel} aria-labelledby="upcoming-heading">
          <header className={styles.panelHeading}><h2 id="upcoming-heading">Upcoming appointments</h2><Link href="/dashboard/appointments">View schedule</Link></header>
          {upcoming?.appointments.length ? <ul className={styles.rows}>{upcoming.appointments.map((appointment) => (
            <li key={appointment.reference}><Link href={scheduleHref(appointment.starts_at.slice(0, 7), appointment.starts_at.slice(0, 10))}>
              <div><strong>{appointment.customer_name}</strong><small>{appointment.service_name}</small></div>
              <time dateTime={appointment.starts_at}>{callTime(appointment.starts_at, business.timezone)}</time>
            </Link></li>
          ))}</ul> : <p className={styles.empty}>{upcoming ? "No upcoming appointments." : "Upcoming appointments are temporarily unavailable."}</p>}
        </section>
      </div>

      <details className={styles.panel}>
        <summary>Business details</summary>
        <div className={styles.businessDetails}>
          <section><h3>Services</h3><ul>{business.services.map((service) => (
            <li key={service.slug}>{service.name} · {service.duration_minutes} min</li>
          ))}</ul></section>
          <section><h3>Bookable resources</h3><ul>{business.resources.map((resource) => <li key={resource}>{resource}</li>)}</ul><p>Slots start every {business.slot_minutes} min.</p></section>
          <section><h3>Working hours</h3>{business.hours.length ? <dl>{business.hours.map((hour) => (
            <div key={hour.weekday}><dt>{weekdays[hour.weekday]}</dt><dd>{hour.opens_at.slice(0, 5)}–{hour.closes_at.slice(0, 5)}</dd></div>
          ))}</dl> : <p>Closed all week.</p>}</section>
        </div>
      </details>
    </section>
  );
}
