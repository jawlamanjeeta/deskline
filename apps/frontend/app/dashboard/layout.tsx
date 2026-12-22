import { AudioLines, UserRound } from "lucide-react";
import Link from "next/link";
import { redirect } from "next/navigation";
import type { ReactNode } from "react";
import { signOut } from "../lib/account-actions";
import { requireWorkspace } from "../lib/workspace";
import styles from "./shell.module.css";
import { MobileNavigation, WorkspaceLinks } from "./navigation";

export default async function DashboardLayout({ children }: { children: ReactNode }) {
  const { account, business } = await requireWorkspace();
  if (!business) redirect("/onboarding");
  return (
    <div className={styles.shell}>
      <aside className={styles.sidebar}>
        <Link href="/dashboard" className={styles.brand}><span><AudioLines size={20} aria-hidden="true" /></span>Deskline</Link>
        <WorkspaceLinks />
      </aside>
      <div className={styles.workspace}>
        <header className={styles.header}>
          <MobileNavigation />
          <Link href="/dashboard" className={styles.workspaceName}>{business.name}</Link>
          <details className={styles.account}>
            <summary aria-label={`Account menu for ${account.name}`}>
              <span className={styles.accountName}>{account.name}</span>
              <UserRound className={styles.accountIcon} size={19} aria-hidden="true" />
            </summary>
            <div className={styles.accountMenu}>
              <p>{account.email}</p>
              <form action={signOut}><button type="submit">Sign out</button></form>
            </div>
          </details>
        </header>
        <main className={styles.main}>{children}</main>
      </div>
    </div>
  );
}
