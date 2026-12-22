import { Check, Clock3, RefreshCw, Unplug } from "lucide-react";
import type { Appointment } from "./schedule";
import styles from "./appointments.module.css";

const states = {
  synced: { label: "Synced", message: "The latest change reached Google Calendar.", icon: Check },
  pending: { label: "Pending", message: "The latest change is queued for Google Calendar.", icon: Clock3 },
  retrying: { label: "Retrying", message: "The last sync attempt failed. Deskline will retry automatically.", icon: RefreshCw },
  unconfigured: { label: "Setup required", message: "This workspace needs Google Calendar setup. The appointment is saved in Deskline.", icon: Unplug },
};

export function CalendarSync({ appointment, configured, explain = false }: {
  appointment: Appointment;
  configured: boolean;
  explain?: boolean;
}) {
  const state = configured ? appointment.calendar_status : "unconfigured";
  const { label, message, icon: Icon } = states[state];
  return (
    <div className={styles.syncState}>
      <span className={styles.syncBadge} data-sync={state}>
        <Icon size={13} aria-hidden="true" />
        <span><span className="sr-only">Google Calendar: </span>{!explain && <span aria-hidden="true">Calendar · </span>}{label}</span>
      </span>
      {explain && <p>{message}</p>}
    </div>
  );
}
