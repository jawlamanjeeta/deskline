"use client";

import { ArrowLeft, X } from "lucide-react";
import { useActionState, useEffect, useRef, useState, type ReactNode } from "react";
import { cancelAppointment, findSlots, saveAppointment } from "./actions";
import { CalendarSync } from "./calendar-sync";
import { formatDay, formatTime, type Appointment, type Service } from "./schedule";
import styles from "./appointments.module.css";

export type DialogState = { mode: "new" } | { mode: "details" | "move" | "cancel"; appointment: Appointment };
type Done = (message: string, day?: string) => void;

function Modal({ title, children, close }: { title: string; children: ReactNode; close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);
  useEffect(() => { heading.current?.focus({ preventScroll: true }); }, [title]);
  return (
    <dialog ref={ref} className={styles.dialog} onClose={close} aria-labelledby="appointment-dialog-title">
      <div className={styles.dialogContent}>
        <header className={styles.dialogHeading}>
          <h2 id="appointment-dialog-title" ref={heading} tabIndex={-1}>{title}</h2>
          <button type="button" className={styles.iconButton} onClick={() => ref.current?.close()} aria-label="Close dialog">
            <X size={19} aria-hidden="true" />
          </button>
        </header>
        {children}
      </div>
    </dialog>
  );
}

function BookingSummary({ appointment, zone }: { appointment: Appointment; zone: string }) {
  return (
    <div className={styles.bookingSummary}>
      <strong>{appointment.customer_name}</strong>
      <dl>
        <div><dt>Service</dt><dd>{appointment.service_name}</dd></div>
        <div><dt>Resource</dt><dd>{appointment.resource_name}</dd></div>
        <div><dt>Date</dt><dd><time dateTime={appointment.starts_at.slice(0, 10)}>{formatDay(appointment.starts_at.slice(0, 10), { weekday: "long", month: "short", day: "numeric", year: "numeric" })}</time></dd></div>
        <div><dt>Time</dt><dd>{formatTime(appointment.starts_at, zone)}–{formatTime(appointment.ends_at, zone)}</dd></div>
      </dl>
    </div>
  );
}

function BackToDetails({ back, disabled }: { back: () => void; disabled?: boolean }) {
  return <button type="button" className={styles.secondary} onClick={back} disabled={disabled}><ArrowLeft size={15} aria-hidden="true" /> Back to details</button>;
}

function SlotForm({ appointment, services, initialDay, today, zone, done, back }: {
  appointment?: Appointment; services: Service[]; initialDay: string; today: string; zone: string; done: Done; back?: () => void;
}) {
  const [lookup, lookupAction, checking] = useActionState(findSlots, {});
  const [result, mutationAction, saving] = useActionState(saveAppointment, {});
  const [day, setDay] = useState(appointment?.starts_at.slice(0, 10) ?? initialDay);
  const [service, setService] = useState(appointment?.service ?? services[0]?.slug ?? "");
  const [requestKey] = useState(() => crypto.randomUUID());
  const matching = lookup.day === day && lookup.service === service;
  const slots = matching ? lookup.slots : undefined;

  useEffect(() => {
    if (result.message) done(result.message, result.day);
  }, [result, done]);

  return (
    <>
      {appointment && <section className={styles.currentBooking} aria-label="Current booking">
        <h3>Current booking</h3><BookingSummary appointment={appointment} zone={zone} />
        <p className={styles.help}>Choose a new time below. The current booking stays in place until you confirm the change.</p>
      </section>}
      <form action={lookupAction} className={styles.form}>
        {appointment ? (
          <>
            <input type="hidden" name="reference" value={appointment.reference} />
            <input type="hidden" name="service" value={service} />
          </>
        ) : (
          <label>Service
            <select name="service" value={service} onChange={(event) => setService(event.target.value)} required>
              {services.map((item) => <option key={item.slug} value={item.slug}>{item.name} · {item.duration_minutes} min</option>)}
            </select>
          </label>
        )}
        <label>{appointment ? "New date" : "Date"}
          <input type="date" name="day" value={day} min={today} onChange={(event) => setDay(event.target.value)} required />
        </label>
        <button type="submit" className={styles.secondary} disabled={checking || saving}>{checking ? "Checking…" : "Check availability"}</button>
        {matching && lookup.error && <p className={styles.error} role="alert">{lookup.error}</p>}
      </form>
      {slots?.length === 0 && <p className={styles.help} role="status">No available times on this date. Choose another date.</p>}
      {slots && slots.length > 0 && (
        <form action={mutationAction} className={styles.form} key={`${lookup.service}:${lookup.day}`}>
          <input type="hidden" name="requestKey" value={requestKey} />
          <input type="hidden" name="service" value={service} />
          {appointment ? <input type="hidden" name="reference" value={appointment.reference} /> :
            <label>Customer name<input name="customer" maxLength={100} required /></label>}
          <label>{appointment ? "New time" : "Available time"}
            <select name="slot" required defaultValue="">
              <option disabled value="">Select a time</option>
              {slots.map((slot) => (
                <option key={`${slot.resource}|${slot.starts_at}`} value={`${slot.resource}|${slot.starts_at}`}>
                  {formatTime(slot.starts_at, zone)}–{formatTime(slot.ends_at, zone)} · {slot.resource_name}
                </option>
              ))}
            </select>
          </label>
          {result.error && <p className={styles.error} role="alert">{result.error}</p>}
          <button type="submit" className={styles.primary} disabled={saving || checking}>
            {saving ? "Saving…" : appointment ? "Confirm reschedule" : "Book appointment"}
          </button>
        </form>
      )}
      {back && <div className={styles.dialogFooter}><BackToDetails back={back} disabled={saving} /></div>}
    </>
  );
}

function CancelForm({ appointment, zone, back, done }: { appointment: Appointment; zone: string; back: () => void; done: Done }) {
  const [result, action, pending] = useActionState(cancelAppointment, {});
  const [requestKey] = useState(() => crypto.randomUUID());
  useEffect(() => {
    if (result.message) done(result.message, result.day);
  }, [result, done]);
  return (
    <form action={action} className={styles.form}>
      <BookingSummary appointment={appointment} zone={zone} />
      <p className={styles.help}>Confirming will cancel this appointment and free the time slot.</p>
      <input type="hidden" name="reference" value={appointment.reference} />
      <input type="hidden" name="requestKey" value={requestKey} />
      {result.error && <p className={styles.error} role="alert">{result.error}</p>}
      <div className={styles.actions}>
        <button type="button" className={styles.secondary} onClick={back} disabled={pending}>Keep appointment</button>
        <button type="submit" className={styles.danger} disabled={pending}>{pending ? "Cancelling…" : "Confirm cancellation"}</button>
      </div>
    </form>
  );
}

export default function AppointmentDialog({ dialog, services, initialDay, today, zone, configured, close, done, change }: {
  dialog: DialogState; services: Service[]; initialDay: string; today: string; zone: string; configured: boolean;
  close: () => void; done: Done; change: (dialog: DialogState) => void;
}) {
  if (dialog.mode === "new") return (
    <Modal title="New appointment" close={close}>
      <SlotForm services={services} initialDay={initialDay} today={today} zone={zone} done={done} />
    </Modal>
  );

  const { appointment, mode } = dialog;
  const back = () => change({ mode: "details", appointment });
  const canChange = appointment.status === "booked" && appointment.starts_at.slice(0, 10) >= today;
  const title = mode === "details" ? "Booking details" : mode === "move" ? "Reschedule appointment" : "Cancel appointment";
  return (
    <Modal title={title} close={close}>
      {mode === "details" && <>
        <div className={styles.detailStatus}>
          <span className={`${styles.badge} ${appointment.status === "booked" ? styles.success : styles.neutral}`}>{appointment.status === "booked" ? "Booked" : "Cancelled"}</span>
          <span className={styles.reference}>Reference <code>{appointment.reference}</code></span>
        </div>
        <BookingSummary appointment={appointment} zone={zone} />
        <section className={styles.detailSync} aria-labelledby="booking-sync-heading">
          <h3 id="booking-sync-heading">Google Calendar</h3>
          <CalendarSync appointment={appointment} configured={configured} explain />
        </section>
        {canChange && <div className={styles.dialogFooter}>
          <button type="button" className={styles.primary} onClick={() => change({ mode: "move", appointment })}>Reschedule</button>
          <button type="button" className={styles.danger} onClick={() => change({ mode: "cancel", appointment })}>Cancel appointment</button>
        </div>}
      </>}
      {mode === "move" && <SlotForm appointment={appointment} services={services} initialDay={initialDay} today={today} zone={zone} done={done} back={back} />}
      {mode === "cancel" && <CancelForm appointment={appointment} zone={zone} back={back} done={done} />}
    </Modal>
  );
}
