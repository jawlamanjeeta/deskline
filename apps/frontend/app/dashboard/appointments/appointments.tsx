"use client";

import { CalendarDays, ChevronDown, ChevronLeft, ChevronRight, Plus, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useState, useTransition } from "react";
import AppointmentDialog, { type DialogState } from "./appointment-dialog";
import { CalendarSync } from "./calendar-sync";
import { adjacentMonth, formatDay, formatTime, scheduleHref, type Appointment, type Service } from "./schedule";
import styles from "./appointments.module.css";

const week = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function BookingRows({ rows, zone, configured, showDate, open }: {
  rows: Appointment[];
  zone: string;
  configured: boolean;
  showDate?: boolean;
  open: (appointment: Appointment) => void;
}) {
  return <ul className={styles.agendaRows} aria-label={showDate ? "Month appointments" : "Day appointments"}>
    {rows.map((item) => (
      <li key={item.reference} className={styles.agendaRow}>
        <div className={styles.agendaTime}>
          {showDate && <time dateTime={item.starts_at.slice(0, 10)}>{formatDay(item.starts_at.slice(0, 10), { month: "short", day: "numeric" })}</time>}
          <strong><time dateTime={item.starts_at}>{formatTime(item.starts_at, zone)}</time></strong>
          <time dateTime={item.ends_at}><span aria-hidden="true">– </span>{formatTime(item.ends_at, zone)}</time>
        </div>
        <div className={styles.agendaInfo}>
          <h3>{item.customer_name}</h3>
          <p>{item.service_name} · {item.resource_name}</p>
          <div className={styles.agendaStatus}>
            <span className={`${styles.badge} ${item.status === "booked" ? styles.success : styles.neutral}`}>
              {item.status === "booked" ? "Booked" : "Cancelled"}
            </span>
            <CalendarSync appointment={item} configured={configured} />
          </div>
        </div>
        <button type="button" className={styles.detailsButton} aria-label={`Details for ${item.customer_name}`} onClick={() => open(item)}>
          Details <ChevronRight size={15} aria-hidden="true" />
        </button>
      </li>
    ))}
  </ul>;
}

export default function Appointments({ data, month, day, today, zone, services, openBooking }: {
  data: { appointments: Appointment[]; calendar_configured: boolean };
  month: string; day: string; today: string; zone: string; services: Service[]; openBooking: boolean;
}) {
  const router = useRouter();
  const [dialog, setDialog] = useState<DialogState | null>(openBooking ? { mode: "new" } : null);
  const [notice, setNotice] = useState("");
  const [refreshing, refresh] = useTransition();
  const grouped = new Map<string, Appointment[]>();
  for (const appointment of data.appointments) {
    const date = appointment.starts_at.slice(0, 10);
    const items = grouped.get(date) ?? [];
    items.push(appointment);
    grouped.set(date, items);
  }
  const monthStart = `${month}-01`;
  const leading = (new Date(`${monthStart}T00:00:00Z`).getUTCDay() + 6) % 7;
  const previous = adjacentMonth(month, -1);
  const next = adjacentMonth(month, 1);
  const length = new Date(Date.parse(`${next}-01T00:00:00Z`) - 86400000).getUTCDate();
  const trailing = (7 - (leading + length) % 7) % 7;
  const monthLabel = formatDay(monthStart, { month: "long", year: "numeric" });
  const rows = grouped.get(day) ?? [];
  const bookedCount = rows.filter((item) => item.status === "booked").length;
  const cancelledCount = rows.length - bookedCount;
  const dayCounts = [bookedCount && `${bookedCount} booked`, cancelledCount && `${cancelledCount} cancelled`].filter(Boolean).join(" · ");

  const close = useCallback(() => {
    setDialog(null);
    if (openBooking) router.replace(scheduleHref(month, day), { scroll: false });
  }, [day, month, openBooking, router]);
  const done = useCallback((message: string, date?: string) => {
    setDialog(null);
    setNotice(message);
    if (date && date !== day) router.push(scheduleHref(date.slice(0, 7), date), { scroll: false });
    else if (openBooking) router.replace(scheduleHref(month, day), { scroll: false });
    else router.refresh();
  }, [day, month, openBooking, router]);

  const startBooking = () => setDialog({ mode: "new" });
  const openDetails = (appointment: Appointment) => setDialog({ mode: "details", appointment });
  const clearNotice = () => setNotice("");

  return (
    <div className={styles.schedule}>
      <header className={styles.heading}>
        <div>
          <h1>Appointments</h1>
          <p className={styles.help}>Schedule times are shown in {zone.replaceAll("_", " ")}.</p>
        </div>
        <button type="button" className={styles.primary} onClick={startBooking}>
          <Plus size={18} aria-hidden="true" /> New appointment
        </button>
      </header>

      <div className={styles.calendarLayout}>
        <section className={styles.panel} aria-labelledby="month-heading">
          <header className={styles.panelHeading}>
            <h2 id="month-heading">{monthLabel}</h2>
            <nav className={styles.monthNav} aria-label="Calendar month">
              <Link href={scheduleHref(today.slice(0, 7), today)} className={styles.secondary} scroll={false} onNavigate={clearNotice}>Today</Link>
              <Link href={scheduleHref(previous)} className={styles.iconButton} aria-label="Previous month" scroll={false} onNavigate={clearNotice}><ChevronLeft size={19} /></Link>
              <Link href={scheduleHref(next)} className={styles.iconButton} aria-label="Next month" scroll={false} onNavigate={clearNotice}><ChevronRight size={19} /></Link>
            </nav>
          </header>
          <div className={styles.week} aria-hidden="true">{week.map((label) => <span key={label}>{label}</span>)}</div>
          <div className={styles.grid}>
            {Array.from({ length: leading }, (_, index) => <span key={`before-${index}`} className={styles.blank} aria-hidden="true" />)}
            {Array.from({ length }, (_, index) => {
              const date = `${month}-${String(index + 1).padStart(2, "0")}`;
              const items = grouped.get(date) ?? [];
              const booked = items.filter((item) => item.status === "booked").length;
              const cancelled = items.length - booked;
              return (
                <Link key={date} href={scheduleHref(month, date)} className={styles.cell} scroll={false} onNavigate={clearNotice}
                  aria-current={day === date ? "date" : undefined}
                  aria-label={`${formatDay(date, { dateStyle: "full" })}${date === today ? ", today" : ""}, ${booked} booked${cancelled ? `, ${cancelled} cancelled` : ""}`}>
                  <span className={date === today ? styles.today : styles.date}>{index + 1}</span>
                  {!!booked && <span className={styles.count} aria-hidden="true">{booked}</span>}
                  {!booked && !!cancelled && <span className={styles.cancelledDot} aria-hidden="true" />}
                </Link>
              );
            })}
            {Array.from({ length: trailing }, (_, index) => <span key={`after-${index}`} className={styles.blank} aria-hidden="true" />)}
          </div>
        </section>

        <section className={styles.panel} aria-labelledby="agenda-heading">
          <header className={styles.panelHeading}>
            <div>
              <h2 id="agenda-heading">Day agenda</h2>
              <p className={styles.agendaDate}><time dateTime={day}>{formatDay(day, { weekday: "long", month: "long", day: "numeric" })}</time></p>
            </div>
            {dayCounts && <span className={`${styles.badge} ${styles.neutral}`}>{dayCounts}</span>}
          </header>
          {notice && <p className={styles.notice} role="status">{notice}</p>}
          {rows.length ? <BookingRows rows={rows} zone={zone} configured={data.calendar_configured} open={openDetails} /> : (
            <div className={styles.empty}>
              <CalendarDays size={24} aria-hidden="true" />
              <p>No appointments on this date.</p>
              {day >= today && <button type="button" className={styles.textButton} onClick={startBooking}>Book an appointment</button>}
            </div>
          )}
        </section>
      </div>

      <section className={`${styles.panel} ${styles.integration}`} aria-labelledby="calendar-sync-heading">
        <div>
          <h2 id="calendar-sync-heading">Google Calendar</h2>
          <p className={styles.help}>{data.calendar_configured
            ? "Configured for this workspace. Each booking shows the sync status of its latest change."
            : "Setup required for this workspace. Appointments are saved in Deskline."}</p>
        </div>
        {data.calendar_configured
          ? <button type="button" className={styles.secondary} onClick={() => refresh(() => router.refresh())} disabled={refreshing}>
            <RefreshCw size={15} aria-hidden="true" /> {refreshing ? "Refreshing…" : "Refresh sync status"}
          </button>
          : <Link href="/dashboard/settings#integrations" className={styles.secondary}>View integrations</Link>}
      </section>

      <details className={`${styles.panel} ${styles.monthList}`}>
        <summary>All appointments this month <ChevronDown size={18} aria-hidden="true" /></summary>
        {data.appointments.length
          ? <BookingRows rows={data.appointments} zone={zone} configured={data.calendar_configured} showDate open={openDetails} />
          : <p className={styles.help}>No appointments this month.</p>}
      </details>

      {dialog && <AppointmentDialog dialog={dialog} services={services} initialDay={day >= today ? day : today} today={today}
        zone={zone} configured={data.calendar_configured} close={close} done={done} change={setDialog} />}
    </div>
  );
}
