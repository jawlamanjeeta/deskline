import { AudioLines } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import styles from "./account.module.css";

export default function AccountLayout({ children }: { children: ReactNode }) {
  return (
    <main className={styles.shell}>
      <Link href="/" className={styles.brand}><AudioLines size={20} aria-hidden="true" /> Deskline</Link>
      <section className={styles.card}>{children}</section>
    </main>
  );
}
