import AccountForm from "../account-form";
import "@fontsource/ibm-plex-mono/latin-400.css";
import { CallAnimation } from "../../landing-motion";
import styles from "../account.module.css";

export const metadata = { title: "Sign in | Deskline" };

export default async function SignInPage({ searchParams }: { searchParams: Promise<{ reset?: string }> }) {
  return (
    <div className={styles.signInSplit}>
      <div className={styles.signInArtwork} aria-hidden="true"><CallAnimation /></div>
      <div className={styles.signInForm}>
        <AccountForm mode="signIn" resetComplete={(await searchParams).reset === "success"} />
      </div>
    </div>
  );
}
