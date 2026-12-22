import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { requireWorkspace } from "../../../lib/workspace";
import workspace from "../../../workspace.module.css";
import { callDuration, callStatuses, callTime, requestHistory, type CallDetails } from "../history";
import styles from "../conversations.module.css";

export const metadata = { title: "Call details | Deskline" };

export default async function ConversationPage({ params }: { params: Promise<{ id: string }> }) {
  const { business } = await requireWorkspace();
  if (!business) redirect("/onboarding");
  const { id } = await params;
  if (!/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(id)) notFound();
  const response = await requestHistory(`/api/conversations/${id}`);
  if (response.status === 404) notFound();
  if (!response.ok) throw new Error("Could not load the conversation.");
  const call: CallDetails = await response.json();
  const zone = business.timezone;

  return (
    <section className={styles.page}>
      <Link href="/dashboard/conversations" className={workspace.textButton}>← Conversations</Link>
      <h1>Call details</h1>
      <div className={styles.summary}>
        <time dateTime={call.started_at}>{callTime(call.started_at, zone)}</time>
        <span>{callDuration(call)}</span>
        <span className={styles.badge} data-status={call.status}>{callStatuses[call.status]}</span>
      </div>
      <div className={styles.columns}>
        <section className={styles.panel} aria-labelledby="transcript-heading">
          <h2 id="transcript-heading">Transcript</h2>
          {call.messages.length ? <ol className={styles.transcript}>
            {call.messages.map((item) => <li key={item.position} data-role={item.role}>
              <div className={styles.entryMeta}>
                <strong>{item.role === "user" ? "Caller" : "Deskline"}</strong>
                <time dateTime={item.recorded_at}>{callTime(item.recorded_at, zone, true)}</time>
              </div>
              <p>{item.content}</p>
              {item.interrupted && <small>Interrupted</small>}
            </li>)}
          </ol> : <p className={workspace.lead}>{call.transcript_expired ? "This transcript expired under the business retention policy." : "No transcript was captured."}</p>}
          {call.transcript_truncated && !call.transcript_expired && <p className={workspace.lead}>This transcript reached the storage limit.</p>}
        </section>
        <section className={styles.panel} aria-labelledby="tool-heading">
          <h2 id="tool-heading">Tool activity</h2>
          {call.tools.length ? <ol className={styles.tools}>
            {call.tools.map((item) => <li key={item.position}>
              <div className={styles.entryMeta}>
                <strong>{item.name.replaceAll("_", " ")}</strong>
                <span className={styles.badge} data-status={item.status}>{item.status === "failed" ? "Failed" : "Finished"}</span>
              </div>
              <time dateTime={item.recorded_at}>{callTime(item.recorded_at, zone, true)}</time>
            </li>)}
          </ol> : <p className={workspace.lead}>No tools were called.</p>}
          {call.tool_log_truncated && <p className={workspace.lead}>This tool log reached the storage limit.</p>}
        </section>
      </div>
    </section>
  );
}
