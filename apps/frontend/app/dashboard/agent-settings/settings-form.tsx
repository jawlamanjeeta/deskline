"use client";

import { useActionState, useState } from "react";
import type { Business } from "../../lib/workspace";
import workspace from "../../workspace.module.css";
import { saveAgentSettings } from "./actions";
import styles from "./settings.module.css";

const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export default function AgentSettingsForm({ business }: { business: Business }) {
  const [result, action, pending] = useActionState(saveAgentSettings, {});
  const [slotMinutes, setSlotMinutes] = useState(String(business.slot_minutes));
  const [services, setServices] = useState(() => business.services.map((service) => ({ ...service, duration: String(service.duration_minutes) })));
  const [hours, setHours] = useState(() => weekdays.map((_, weekday) => {
    const current = business.hours.find((item) => item.weekday === weekday);
    return { open: !!current, opens: current?.opens_at.slice(0, 5) ?? "09:00", closes: current?.closes_at.slice(0, 5) ?? "17:00" };
  }));
  const [edited, setEdited] = useState(false);

  function changeService(slug: string, changes: { name?: string; duration?: string }) {
    setServices((previous) => previous.map((service) => service.slug === slug ? { ...service, ...changes } : service));
  }

  function changeHours(weekday: number, changes: { open?: boolean; opens?: string; closes?: string }) {
    setHours((previous) => previous.map((day, index) => index === weekday ? { ...day, ...changes } : day));
  }

  return (
    <form action={action} className={`${workspace.setupForm} ${styles.form}`} onChange={() => setEdited(true)} onSubmit={() => setEdited(false)}>
      <fieldset disabled={pending}>
        <legend>Services</legend>
        <p className={workspace.hint}>Service lengths apply when booking or rescheduling. Existing bookings keep their saved start and end times.</p>
        <div className={styles.rows}>
          {services.map((service, index) => (
            <div className={styles.serviceRow} key={service.slug}>
              <input type="hidden" name="service" value={service.slug} />
              <div className={workspace.fields}>
                <label>Service {index + 1} name<input required maxLength={100} name={`name:${service.slug}`} value={service.name}
                  onChange={(event) => changeService(service.slug, { name: event.target.value })} /></label>
                <label>Duration (minutes)<input required type="number" min={5} max={480} name={`duration:${service.slug}`} value={service.duration}
                  onChange={(event) => changeService(service.slug, { duration: event.target.value })} /></label>
              </div>
              {!business.services.some((item) => item.slug === service.slug) && !result.savedServices?.includes(service.slug) && (
                <button className={workspace.textButton} type="button" onClick={() => {
                  setEdited(true);
                  setServices((previous) => previous.filter((item) => item.slug !== service.slug));
                }}>Remove new service</button>
              )}
            </div>
          ))}
        </div>
        <button type="button" className={styles.add} disabled={services.length >= 50} onClick={() => {
          setEdited(true);
          setServices((previous) => [...previous, { slug: `service-${crypto.randomUUID()}`, name: "", duration_minutes: 30, duration: "30" }]);
        }}>Add service</button>
      </fieldset>

      <fieldset disabled={pending}>
        <legend>Working hours</legend>
        <p className={workspace.hint}>Hours use the workspace time zone, {business.timezone.replaceAll("_", " ")}.</p>
        <div className={styles.rows}>
          {weekdays.map((day, weekday) => (
            <div className={styles.dayRow} key={day}>
              <label className={styles.day}><input type="checkbox" name="open" value={weekday} checked={hours[weekday].open}
                aria-label={`Open on ${day}`} onChange={(event) => changeHours(weekday, { open: event.target.checked })} />{day}</label>
              {hours[weekday].open ? <div className={workspace.fields}>
                <label>Opens<input type="time" required name={`opens:${weekday}`} aria-label={`${day} opening time`} value={hours[weekday].opens}
                  onChange={(event) => changeHours(weekday, { opens: event.target.value })} /></label>
                <label>Closes<input type="time" required name={`closes:${weekday}`} aria-label={`${day} closing time`} value={hours[weekday].closes}
                  onChange={(event) => changeHours(weekday, { closes: event.target.value })} /></label>
              </div> : <span className={workspace.hint}>Closed</span>}
            </div>
          ))}
        </div>
      </fieldset>
      <fieldset disabled={pending}>
        <legend>Slot spacing</legend>
        <div className={workspace.fields}>
          <label>Minutes between slot starts<input name="slot_minutes" type="number" min={5} max={120} value={slotMinutes} required
            onChange={(event) => setSlotMinutes(event.target.value)} />
            <span className={workspace.hint}>A 30-minute interval offers starts such as 9:00 and 9:30.</span>
          </label>
        </div>
      </fieldset>
      <div className={styles.footer}>
        <button type="submit" className={workspace.submit} disabled={pending}>{pending ? "Saving…" : "Save agent settings"}</button>
        {!edited && !pending && result.savedServices && <p role="status">Agent settings saved. New calls will use these booking rules.</p>}
        {!edited && !pending && result.error && <p role="alert" className={workspace.error}>{result.error}</p>}
      </div>
    </form>
  );
}
