import Link from "next/link";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { backendRequest, requireWorkspace, sessionCookie } from "../../lib/workspace";
import workspace from "../../workspace.module.css";
import Charts from "./charts";
import { dateLabel, latency, rate, type DailyMetrics, type Metrics } from "./metrics";
import styles from "./analytics.module.css";

export const metadata = { title: "Analytics | Deskline" };

export default async function AnalyticsPage({ searchParams }: { searchParams: Promise<{ days?: string }> }) {
  const { business } = await requireWorkspace();
  if (!business) redirect("/onboarding");
  const days = (await searchParams).days === "30" ? "30" : "7";
  const token = (await cookies()).get(sessionCookie)?.value;
  const response = await backendRequest(`/api/analytics?days=${days}`, { token });
  if (response.status === 401) redirect("/sign-in");
  if (!response.ok) throw new Error("Could not load analytics.");
  const { summary, daily, timezone }: { summary: Metrics; daily: DailyMetrics[]; timezone: string } = await response.json();

  return (
    <section className={styles.page}>
      <header className={styles.header}>
        <div><h1>Analytics</h1><p className={workspace.lead}>Saved calls for {business.name} · {timezone}</p></div>
        <nav className={styles.ranges} aria-label="Analytics date range">
          {(["7", "30"] as const).map((range) => (
            <Link key={range} href={`/dashboard/analytics?days=${range}`} aria-current={range === days ? "page" : undefined}>
              Last {range} days
            </Link>
          ))}
        </nav>
      </header>

      <dl className={styles.metrics}>
        <div><dt>Saved calls</dt><dd>{summary.calls}</dd><p>{summary.ended} ended · {summary.failed} failed · {summary.interrupted} interrupted</p></div>
        <div><dt>Median reply latency</dt><dd>{latency(summary.median_ms)}</dd><p>{summary.replies} measured replies</p></div>
        <div><dt>P95 reply latency</dt><dd>{latency(summary.p95_ms)}</dd><p>Average {latency(summary.average_ms)}</p></div>
        <div><dt>Appointment task completion</dt><dd>{rate(summary)}</dd><p>{summary.completed_tasks} of {summary.tasks} confirmed actions completed</p></div>
      </dl>

      {summary.calls === 0 ? <div className={styles.empty}>
        <p>No saved calls in this period.</p>
        <Link href="/dashboard/playground" className={workspace.textButton}>Open voice playground</Link>
      </div> : <>
        <Charts daily={daily} />
        <details className={styles.tablePanel}>
          <summary>View daily data</summary>
          <div className={styles.scroll}>
            <table>
              <caption className="sr-only">Daily analytics in {timezone}</caption>
              <thead><tr><th scope="col">Day</th><th scope="col">Calls</th><th scope="col">Replies</th><th scope="col">Median</th><th scope="col">P95</th><th scope="col">Completed actions</th></tr></thead>
              <tbody>{daily.map((row) => <tr key={row.day}>
                <th scope="row">{dateLabel(row.day)}</th><td>{row.calls}</td><td>{row.replies}</td>
                <td>{latency(row.median_ms)}</td><td>{latency(row.p95_ms)}</td><td>{row.completed_tasks} / {row.tasks}</td>
              </tr>)}</tbody>
            </table>
          </div>
        </details>
      </>}
      <footer className={styles.definitions}>
        <p>Calls are grouped by their start date in the business time zone. Reply latency measures detected speech end to agent audio start. Older calls may have no timing samples.</p>
        <p>Task completion covers confirmed bookings, reschedules, and cancellations that the appointment API verified. Availability and FAQ lookups are excluded.</p>
      </footer>
    </section>
  );
}
