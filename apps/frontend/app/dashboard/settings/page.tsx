import { ArrowRight, SlidersHorizontal } from "lucide-react";
import Link from "next/link";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { backendRequest, requireWorkspace, sessionCookie } from "../../lib/workspace";
import workspace from "../../workspace.module.css";
import { BusinessForm, NotificationForm, PasswordForm, ProfileForm, RetentionForm, SessionForm } from "./forms";
import styles from "./settings.module.css";

export const metadata = { title: "Business settings | Deskline" };

type Settings = {
  business: { name: string; timezone: string; transcript_retention_days: number | null };
  integrations: { calendar_configured: boolean; password_email: "smtp" | "development_outbox" | "unavailable" };
  notifications: { notify_appointments: boolean; notify_call_failures: boolean;
    recent: { kind: "appointment" | "call"; title: string; occurred_at: string; conversation_id: string | null }[] };
};

const sections = [["business", "Workspace details"], ["profile", "Profile"], ["integrations", "Integrations"],
  ["notifications", "Notifications"], ["security-privacy", "Security & privacy"]];

export default async function SettingsPage() {
  const { account, business } = await requireWorkspace();
  if (!business) redirect("/onboarding");
  const token = (await cookies()).get(sessionCookie)?.value;
  const response = await backendRequest("/api/settings", { token });
  if (response.status === 401) redirect("/sign-in");
  if (!response.ok) throw new Error("Could not load settings.");
  const settings: Settings = await response.json();
  const calendar = settings.integrations.calendar_configured;
  const mail = settings.integrations.password_email;
  const date = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "short", timeZone: settings.business.timezone });

  return <section className={styles.page}>
    <header className={styles.heading}>
      <div><h1>Business settings</h1><p className={workspace.lead}>Manage your workspace, integrations, account, and privacy.</p></div>
      <Link href="/dashboard/agent-settings" className={styles.agentLink}><SlidersHorizontal size={17} aria-hidden="true" /> Agent settings</Link>
    </header>
    <nav aria-label="Settings sections" className={styles.tabs}>
      {sections.map(([id, label]) => <a key={id} href={`#${id}`}>{label}</a>)}
    </nav>
    <div className={styles.columns}>
      <section className={workspace.tile} id="business" aria-labelledby="business-heading">
        <h2 id="business-heading">Workspace details</h2>
        <BusinessForm name={settings.business.name} timezone={settings.business.timezone} />
        <Link href="/dashboard/agent-settings" className={styles.scopeLink}>Manage services and working hours <ArrowRight size={15} aria-hidden="true" /></Link>
      </section>
      <section className={workspace.tile} id="profile" aria-labelledby="profile-heading">
        <h2 id="profile-heading">Profile</h2>
        <ProfileForm name={account.name} email={account.email} />
      </section>
      <section className={`${workspace.tile} ${styles.full}`} id="integrations" aria-labelledby="integrations-heading">
        <h2 id="integrations-heading">Integrations</h2>
        <div className={styles.integration}>
          <div><h3>Google Calendar</h3><p>{calendar ? "Deskline queues appointment changes for the configured calendar." : "Calendar sync is set up on the server for a designated workspace."}</p></div>
          <span className={styles.badge} data-enabled={calendar}>{calendar ? "Configured" : "Setup required"}</span>
        </div>
        <div className={styles.integration}>
          <div><h3>Password recovery email</h3><p>{mail === "smtp" ? "Reset links are sent through the configured SMTP server." : mail === "development_outbox" ? "Reset messages go to the local development outbox." : "Password reset delivery requires server configuration."}</p></div>
          <span className={styles.badge} data-enabled={mail !== "unavailable"}>{({ smtp: "SMTP", development_outbox: "Local outbox", unavailable: "Unavailable" })[mail]}</span>
        </div>
      </section>
      <section className={`${workspace.tile} ${styles.full}`} id="notifications" aria-labelledby="notifications-heading">
        <h2 id="notifications-heading">Notifications</h2>
        <p className={workspace.lead}>Choose the activity you see here. Preferences apply to your account.</p>
        <div className={styles.inner}>
          <NotificationForm appointments={settings.notifications.notify_appointments} calls={settings.notifications.notify_call_failures} />
          <div className={styles.activity}>
            <h3>Recent notifications</h3>
            {settings.notifications.recent.length ? <ul>{settings.notifications.recent.map((item, index) => (
              <li key={`${item.kind}-${item.occurred_at}-${index}`}>
                <Link href={item.conversation_id ? `/dashboard/conversations/${item.conversation_id}` : "/dashboard/appointments"} className={workspace.textButton}>{item.title}</Link>
                <time dateTime={item.occurred_at}>{date.format(new Date(item.occurred_at))}</time>
              </li>
            ))}</ul> : <p className={workspace.hint}>No matching activity in the last seven days.</p>}
          </div>
        </div>
      </section>
      <section className={`${workspace.tile} ${styles.full}`} id="security-privacy" aria-labelledby="security-heading">
        <h2 id="security-heading">Security &amp; privacy</h2>
        <div className={styles.inner}>
          <div><h3>Change password</h3><p className={workspace.hint}>Changing your password signs you out everywhere.</p><PasswordForm /></div>
          <div><h3>Sessions</h3><p className={workspace.hint}>Sign out other browsers and devices while keeping this session.</p><SessionForm />
            <h3>Transcript retention</h3><p className={workspace.hint}>Applies to this business. Call status, tool activity, and analytics are retained after transcript text expires.</p><RetentionForm days={settings.business.transcript_retention_days} />
          </div>
        </div>
      </section>
    </div>
  </section>;
}
