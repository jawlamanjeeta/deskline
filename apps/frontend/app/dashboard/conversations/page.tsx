import Link from "next/link";
import { redirect } from "next/navigation";
import { requireWorkspace } from "../../lib/workspace";
import workspace from "../../workspace.module.css";
import { callDuration, callStatuses, callTime, requestHistory, type Call } from "./history";
import styles from "./conversations.module.css";

export const metadata = { title: "Conversations | Deskline" };

export default async function ConversationsPage({ searchParams }: { searchParams: Promise<{ page?: string }> }) {
  const { business } = await requireWorkspace();
  if (!business) redirect("/onboarding");
  const rawPage = (await searchParams).page;
  const page = typeof rawPage === "string" && /^[1-9]\d{0,4}$/.test(rawPage) && Number(rawPage) <= 10000
    ? Number(rawPage) : 1;
  const response = await requestHistory(`/api/conversations?page=${page}`);
  if (!response.ok) throw new Error("Could not load conversation history.");
  const { conversations, has_more }: { conversations: Call[]; has_more: boolean } = await response.json();

  return (
    <section className={styles.page}>
      <header className={styles.heading}>
        <div><h1>Conversations</h1><p className={workspace.lead}>Call history for {business.name}. Times are shown in {business.timezone}.</p></div>
        <Link href="/dashboard/playground" className={workspace.textButton}>Open voice playground</Link>
      </header>
      {conversations.length ? (
        <ul className={styles.list} aria-label="Saved calls">
          {conversations.map((call) => (
            <li key={call.id}>
              <Link href={`/dashboard/conversations/${call.id}`} prefetch={false} className={styles.callRow}>
                <time dateTime={call.started_at}>{callTime(call.started_at, business.timezone)}</time>
                <span className={styles.duration}>{callDuration(call)}</span>
                <span className={styles.badge} data-status={call.status}>{callStatuses[call.status]}</span>
                <span className={styles.detailsLabel}>View call <span aria-hidden="true">→</span></span>
              </Link>
            </li>
          ))}
        </ul>
      ) : <p className={styles.empty}>{page === 1 ? "Saved calls will appear here after they end." : "No calls on this page."}</p>}
      {(page > 1 || has_more) && <nav className={styles.pagination} aria-label="Conversation history pages">
        {page > 1 && <Link href={`/dashboard/conversations?page=${page - 1}`} className={workspace.textButton}>Newer calls</Link>}
        {has_more && page < 10000 && <Link href={`/dashboard/conversations?page=${page + 1}`} className={workspace.textButton}>Older calls</Link>}
      </nav>}
    </section>
  );
}
