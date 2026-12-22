"use client";

import { ArrowLeft, ArrowRight, Check } from "lucide-react";
import { useActionState, useEffect, useRef, useState, type FormEvent } from "react";
import { saveBusiness } from "../lib/account-actions";
import workspace from "../workspace.module.css";
import styles from "./setup.module.css";

const week = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const zones = ["Asia/Kolkata", "Asia/Singapore", "Europe/London", "America/New_York", "America/Los_Angeles", "Australia/Sydney", "UTC"];
const steps = ["Business", "Booking", "Working hours", "Test call"];
const titles = ["Business details", "First bookable service", "When callers can book"];
const initial = { name: "", timezone: "", service: "", resource: "", duration: "30", interval: "30", opens: "09:00", closes: "17:00" };

export default function OnboardingForm() {
  const [state, action, pending] = useActionState(saveBusiness, {});
  const [step, setStep] = useState(0);
  const [draft, setDraft] = useState(initial);
  const [days, setDays] = useState([0, 1, 2, 3, 4]);
  const [stepError, setStepError] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);

  useEffect(() => {
    if (moved.current) heading.current?.focus({ preventScroll: true });
  }, [step]);

  function update(field: keyof typeof initial, value: string) {
    setDraft((previous) => ({ ...previous, [field]: value }));
    if (stepError) setStepError("");
  }

  function goTo(next: number) {
    moved.current = true;
    setStepError("");
    setStep(next);
  }

  function validateStep(event: FormEvent<HTMLFormElement>) {
    if (step === 2) {
      if (days.length > 0 && draft.opens < draft.closes) return;
      event.preventDefault();
      setStepError(days.length === 0 ? "Choose at least one open day." : "Closing time must be after opening time.");
      return;
    }

    event.preventDefault();
    if (step === 0) {
      if (!draft.name.trim()) {
        setStepError("Enter your business name.");
        return;
      }
      try { new Intl.DateTimeFormat("en", { timeZone: draft.timezone.trim() }); } catch {
        setStepError("Enter a time zone such as Asia/Kolkata or choose your browser’s time zone.");
        return;
      }
    } else if (!draft.service.trim() || !draft.resource.trim()) {
      setStepError("Enter a service and the resource it uses.");
      return;
    }
    goTo(step + 1);
  }

  return (
    <div className={styles.wizard}>
      <ol className={styles.steps} aria-label="Workspace setup progress">
        {steps.map((label, index) => (
          <li key={label} aria-current={index === step ? "step" : undefined} data-complete={index < step}>
            <span className={styles.stepNumber} aria-hidden="true">{index < step ? <Check size={15} /> : index + 1}</span>
            <span>{label}</span>
          </li>
        ))}
      </ol>

      <form action={action} onSubmit={validateStep} className={styles.card} aria-labelledby="setup-step-title">
        <h2 ref={heading} tabIndex={-1} id="setup-step-title">{titles[step]}</h2>
        {step === 0 && <>
          <p className={styles.description}>The name appears in your workspace. The time zone determines when callers can book.</p>
          <div className={`${workspace.fields} ${styles.fields}`}>
            <label>Business name<input name="name" autoComplete="organization" maxLength={100} value={draft.name} onChange={(event) => update("name", event.target.value)} required /></label>
            <div className={styles.zoneField}>
              <label>Time zone<input name="timezone" placeholder="Asia/Kolkata" list="setup-timezones" maxLength={80}
                value={draft.timezone} onChange={(event) => update("timezone", event.target.value)} required /></label>
              <button type="button" className={styles.textButton} onClick={() => update("timezone", Intl.DateTimeFormat().resolvedOptions().timeZone)}>Use my time zone</button>
              <datalist id="setup-timezones">{zones.map((zone) => <option key={zone} value={zone} />)}</datalist>
            </div>
          </div>
        </>}

        {step === 1 && <>
          <p className={styles.description}>Choose a service your receptionist can offer and the person, room, or equipment it needs.</p>
          <div className={`${workspace.fields} ${styles.fields}`}>
            <label>Service name<input name="service" placeholder="Consultation" maxLength={100} value={draft.service} onChange={(event) => update("service", event.target.value)} required /></label>
            <label>Bookable resource<input name="resource" placeholder="Meeting room or staff member" maxLength={100} value={draft.resource} onChange={(event) => update("resource", event.target.value)} required /></label>
            <label>Appointment length (minutes)<input name="duration" type="number" min={5} max={480} value={draft.duration} onChange={(event) => update("duration", event.target.value)} required /></label>
            <label>Time between slot starts (minutes)<input name="interval" type="number" min={5} max={120} value={draft.interval} onChange={(event) => update("interval", event.target.value)} required /></label>
          </div>
        </>}

        {step === 2 && <fieldset disabled={pending} className={styles.hours}>
          <p className={styles.description}>Set the hours shared by your open days. You can adjust individual days later in Agent settings.</p>
          {(["name", "timezone", "service", "resource", "duration", "interval"] as const).map((field) => (
            <input key={field} type="hidden" name={field} value={draft[field].trim()} />
          ))}
          <div className={styles.days} aria-label="Open days" role="group">
            {week.map((day, index) => (
              <label key={day}><input name="day" type="checkbox" value={index} checked={days.includes(index)} onChange={(event) => {
                const checked = event.target.checked;
                setDays((previous) => checked ? [...previous, index] : previous.filter((value) => value !== index));
                setStepError("");
              }} />{day}</label>
            ))}
          </div>
          <div className={`${workspace.fields} ${styles.fields}`}>
            <label>Opens at<input type="time" name="opens" value={draft.opens} onChange={(event) => update("opens", event.target.value)} required /></label>
            <label>Closes at<input type="time" name="closes" value={draft.closes} onChange={(event) => update("closes", event.target.value)} required /></label>
          </div>
        </fieldset>}

        {(stepError || (step === 2 && state.error)) && <p role="alert" className={workspace.error}>{stepError || state.error}</p>}
        <div className={styles.actions}>
          {step > 0 && <button type="button" className={styles.back} onClick={() => goTo(step - 1)} disabled={pending}><ArrowLeft size={17} aria-hidden="true" /> Back</button>}
          <button type="submit" className={`${workspace.submit} ${styles.continue}`} disabled={pending}>
            {pending ? "Creating workspace…" : step === 2 ? "Create workspace" : "Continue"} <ArrowRight size={17} aria-hidden="true" />
          </button>
        </div>
      </form>
    </div>
  );
}
