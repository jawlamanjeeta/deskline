import { ArrowRight, Mic } from "lucide-react";
import Link from "next/link";
import { redirect } from "next/navigation";
import { requireWorkspace } from "../../lib/workspace";
import workspace from "../../workspace.module.css";
import AgentSettingsForm from "./settings-form";
import styles from "./settings.module.css";

export const metadata = { title: "Agent settings | Deskline" };

export default async function AgentSettingsPage() {
  const { business } = await requireWorkspace();
  if (!business) redirect("/onboarding");
  return (
    <section>
      <header className={styles.heading}>
        <div><h1>Agent settings</h1><p className={workspace.lead}>Control what your receptionist can book and when callers can book it.</p></div>
        <Link href="/dashboard/playground" className={styles.testLink}><Mic size={18} aria-hidden="true" /> Test receptionist</Link>
      </header>
      <p className={styles.scope}>Edit your workspace name and time zone in <Link href="/dashboard/settings#business">Business settings <ArrowRight size={15} aria-hidden="true" /></Link>.</p>
      <AgentSettingsForm business={business} />
    </section>
  );
}
