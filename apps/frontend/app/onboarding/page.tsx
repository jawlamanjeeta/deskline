import Link from "next/link";
import { redirect } from "next/navigation";
import { signOut } from "../lib/account-actions";
import { requireWorkspace } from "../lib/workspace";
import OnboardingForm from "./setup-form";
import workspace from "../workspace.module.css";
import styles from "./setup.module.css";

export const metadata = { title: "Set up your business | Deskline" };

export default async function OnboardingPage() {
  const { business } = await requireWorkspace();
  if (business) redirect("/dashboard");
  return (
    <main className={styles.page}>
      <header className={styles.top}>
        <Link href="/" className={workspace.brand}>Deskline</Link>
        <form action={signOut}><button className={workspace.textButton}>Sign out</button></form>
      </header>
      <h1>Set up your workspace</h1>
      <OnboardingForm />
    </main>
  );
}
