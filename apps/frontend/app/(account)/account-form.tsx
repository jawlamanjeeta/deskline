"use client";

import { useActionState, useEffect, useState } from "react";
import Link from "next/link";
import { forgotPassword, resetPassword, signIn, signUp } from "../lib/account-actions";
import styles from "./account.module.css";

const actions = { signIn, signUp, forgotPassword, resetPassword };
type Mode = keyof typeof actions;

const labels = {
  signIn: { title: "Welcome back.", description: "Sign in to your Deskline workspace.", submit: "Sign in" },
  signUp: { title: "Set up your front desk.", description: "Create your account to get your business started.", submit: "Create account" },
  forgotPassword: { title: "Forgot your password?", description: "Enter your account email to request a reset link.", submit: "Send reset link" },
  resetPassword: { title: "Choose a new password.", description: "Use at least 12 characters.", submit: "Reset password" },
};

export default function AccountForm({ mode, resetComplete = false }: { mode: Mode; resetComplete?: boolean }) {
  const [state, action, pending] = useActionState(actions[mode], {});
  const [token, setToken] = useState<string | null>(null);
  const copy = labels[mode];

  useEffect(() => {
    if (mode !== "resetPassword") return;
    const resetToken = new URLSearchParams(window.location.hash.slice(1)).get("token");
    setToken((current) => current ?? resetToken ?? "");
    if (resetToken) window.history.replaceState(null, "", window.location.pathname);
  }, [mode]);

  return (
    <>
      <h1>{copy.title}</h1>
      <p className={styles.lead}>{copy.description}</p>
      {resetComplete && <p role="status" className={styles.notice}>Password updated. Sign in with your new password.</p>}
      {state.message && <p role="status" className={styles.notice}>{state.message}</p>}
      {mode === "resetPassword" && token === "" ? (
        <p className={styles.error}>Open the reset link from your email, or <Link href="/forgot-password">request a new one</Link>.</p>
      ) : (
        <form action={action} className={styles.form}>
          {mode === "signUp" && <label>Your name<input name="name" autoComplete="name" maxLength={80} required /></label>}
          {mode !== "resetPassword" && (
            <label>Email address<input type="email" name="email" autoComplete="email" maxLength={254} required /></label>
          )}
          {mode === "resetPassword" && <input type="hidden" name="token" value={token ?? ""} />}
          {mode !== "forgotPassword" && (
            <label>
              {mode === "resetPassword" ? "New password" : "Password"}
              <input name="password" type="password" autoComplete={mode === "signIn" ? "current-password" : "new-password"}
                minLength={mode === "signIn" ? undefined : 12} maxLength={128} required />
              {mode === "signUp" && <span className={styles.hint}>Use at least 12 characters.</span>}
            </label>
          )}
          {mode === "resetPassword" && (
            <label>Confirm new password<input type="password" name="confirm" autoComplete="new-password" minLength={12} maxLength={128} required /></label>
          )}
          {mode === "signIn" && <Link href="/forgot-password" className={styles.forgot}>Forgot password?</Link>}
          {state.error && <p role="alert" className={styles.error}>{state.error}</p>}
          <button className={styles.submit} disabled={pending || (mode === "resetPassword" && !token)}>
            {pending ? "Please wait…" : copy.submit}
          </button>
        </form>
      )}
      <p className={styles.alternate}>
        {mode === "signIn" ? <>New to Deskline? <Link href="/sign-up">Create an account</Link></> :
          mode === "signUp" ? <>Already registered? <Link href="/sign-in">Sign in</Link></> :
            <Link href="/sign-in">Back to sign in</Link>}
      </p>
    </>
  );
}
