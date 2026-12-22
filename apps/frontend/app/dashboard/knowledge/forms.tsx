"use client";

import { useActionState } from "react";
import workspace from "../../workspace.module.css";
import { removeSource, saveFAQ, uploadDocument } from "./actions";
import styles from "./knowledge.module.css";

function Feedback({ error, saved }: { error?: string; saved?: string }) {
  return error ? <p role="alert" className={workspace.error}>{error}</p>
    : saved ? <p role="status" className={styles.saved}>{saved}</p> : null;
}

export function FAQForm({ faq }: { faq?: { id: string; title: string; answer: string | null } }) {
  const [state, action, pending] = useActionState(saveFAQ, {});
  return (
    <form action={action} className={styles.form}>
      {faq && <input type="hidden" name="id" value={faq.id} />}
      <label>Question<input name="question" maxLength={180} defaultValue={faq?.title} required /></label>
      <label>Answer<textarea name="answer" maxLength={1400} defaultValue={faq?.answer ?? ""} rows={3} required /></label>
      <button className={workspace.submit} disabled={pending}>{pending ? "Saving…" : faq ? "Save FAQ" : "Add FAQ"}</button>
      <Feedback {...state} />
    </form>
  );
}

export function DocumentForm() {
  const [state, action, pending] = useActionState(uploadDocument, {});
  return (
    <form action={action} className={styles.form}>
      <label>Document<input type="file" name="file" accept=".txt,.md" required /></label>
      <p className={workspace.hint}>UTF-8 text or Markdown, up to 128 KB.</p>
      <button className={workspace.submit} disabled={pending}>{pending ? "Uploading…" : "Upload document"}</button>
      <Feedback {...state} />
    </form>
  );
}

export function DeleteSource({ id, title }: { id: string; title: string }) {
  const [state, action, pending] = useActionState(removeSource, {});
  return (
    <form action={action} onSubmit={(event) => { if (!window.confirm(`Remove “${title}” from the knowledge base?`)) event.preventDefault(); }}>
      <input type="hidden" name="id" value={id} />
      <button className={workspace.textButton} disabled={pending} aria-label={`Remove ${title}`}>{pending ? "Removing…" : "Remove"}</button>
      <Feedback {...state} />
    </form>
  );
}
