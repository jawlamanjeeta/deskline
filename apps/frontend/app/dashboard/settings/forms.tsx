"use client";

import { useActionState, useState } from "react";
import workspace from "../../workspace.module.css";
import { saveBusinessDetails, saveNotifications, saveProfile, saveRetention, signOutOtherSessions, updatePassword } from "./actions";
import styles from "./settings.module.css";

function Feedback({ state }: { state: { error?: string; saved?: string } }) {
  return state.error ? <p role="alert" className={workspace.error}>{state.error}</p>
    : state.saved ? <p role="status" className={styles.saved}>{state.saved}</p> : null;
}

export function ProfileForm({ name, email }: { name: string; email: string }) {
  const [state, action, pending] = useActionState(saveProfile, {});
  return <form className={styles.form} action={action}>
    <label>Display name<input name="display_name" maxLength={80} defaultValue={name} required autoComplete="name" /></label>
    <p className={styles.readonly}><strong>Sign-in email</strong><span>{email}</span></p>
    <button className={workspace.submit} disabled={pending}>{pending ? "Saving…" : "Save profile"}</button>
    <Feedback state={state} />
  </form>;
}

export function BusinessForm({ name, timezone }: { name: string; timezone: string }) {
  const [state, action, pending] = useActionState(saveBusinessDetails, {});
  return <form className={styles.form} action={action}>
    <label>Business name<input name="name" defaultValue={name} maxLength={100} autoComplete="organization" required /></label>
    <label>Time zone<input name="timezone" defaultValue={timezone} maxLength={80} required />
      <span className={workspace.hint}>Use an IANA time zone, such as Asia/Kolkata.</span>
    </label>
    <button className={workspace.submit} disabled={pending}>{pending ? "Saving…" : "Save business settings"}</button>
    <Feedback state={state} />
  </form>;
}

export function NotificationForm({ appointments, calls }: { appointments: boolean; calls: boolean }) {
  const [state, action, pending] = useActionState(saveNotifications, {});
  return <form className={styles.form} action={action}>
    <label className={styles.checkbox}><input type="checkbox" name="notify_appointments" defaultChecked={appointments} /> Appointment updates</label>
    <label className={styles.checkbox}><input type="checkbox" name="notify_call_failures" defaultChecked={calls} /> Failed or interrupted calls</label>
    <button className={workspace.submit} disabled={pending}>{pending ? "Saving…" : "Save preferences"}</button>
    <Feedback state={state} />
  </form>;
}

export function RetentionForm({ days }: { days: number | null }) {
  const [state, action, pending] = useActionState(saveRetention, {});
  const [selection, setSelection] = useState(String(days ?? "keep"));
  return <form className={styles.form} action={action}>
    <label>Keep transcript text<select name="retention_days" value={selection} onChange={(event) => setSelection(event.target.value)}>
      <option value="keep">Indefinitely</option><option value="7">7 days</option><option value="30">30 days</option><option value="90">90 days</option>
    </select></label>
    {selection !== "keep" && <label className={styles.checkbox}>
      <input type="checkbox" name="confirm_expiry" required key={selection} /> Delete transcripts older than {selection} days.
    </label>}
    <button className={workspace.submit} disabled={pending}>{pending ? "Saving…" : "Save retention"}</button>
    <Feedback state={state} />
  </form>;
}

export function PasswordForm() {
  const [state, action, pending] = useActionState(updatePassword, {});
  return <form className={styles.form} action={action}>
    <label>Current password<input name="current_password" type="password" autoComplete="current-password" maxLength={128} required /></label>
    <label>New password<input name="new_password" type="password" autoComplete="new-password" minLength={12} maxLength={128} required />
      <span className={workspace.hint}>Use at least 12 characters.</span>
    </label>
    <label>Confirm new password<input name="confirm" type="password" autoComplete="new-password" minLength={12} maxLength={128} required /></label>
    <button className={workspace.submit} disabled={pending}>{pending ? "Updating…" : "Change password"}</button>
    <Feedback state={state} />
  </form>;
}

export function SessionForm() {
  const [state, action, pending] = useActionState(signOutOtherSessions, {});
  return <form className={styles.form} action={action}>
    <button className={styles.secondary} disabled={pending}>{pending ? "Signing out…" : "Sign out other sessions"}</button>
    <Feedback state={state} />
  </form>;
}
