import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { backendRequest, requireWorkspace, sessionCookie } from "../../lib/workspace";
import workspace from "../../workspace.module.css";
import { DeleteSource, DocumentForm, FAQForm } from "./forms";
import styles from "./knowledge.module.css";

export const metadata = { title: "Knowledge base | Deskline" };

type Source = { id: string; kind: "faq" | "document"; title: string; answer: string | null };

export default async function KnowledgePage() {
  const { business } = await requireWorkspace();
  if (!business) redirect("/onboarding");
  const token = (await cookies()).get(sessionCookie)?.value;
  const response = await backendRequest("/api/knowledge", { token });
  if (response.status === 401) redirect("/sign-in");
  if (!response.ok) throw new Error("Could not load the knowledge base.");
  const { sources }: { sources: Source[] } = await response.json();
  const faqs = sources.filter((source) => source.kind === "faq");
  const documents = sources.filter((source) => source.kind === "document");

  return (
    <section>
      <h1>Knowledge base</h1>
      <p className={workspace.lead}>Add answers and reference documents Deskline can use on calls for {business.name}.</p>
      <div className={styles.columns}>
        <section className={workspace.tile} aria-labelledby="faq-heading">
          <h2 id="faq-heading">FAQs</h2>
          <FAQForm />
          <div className={styles.items}>
            {faqs.length ? faqs.map((faq) => (
              <details key={`${faq.id}:${faq.title}:${faq.answer}`} className={styles.item}>
                <summary>{faq.title}</summary>
                <FAQForm faq={faq} />
                <DeleteSource id={faq.id} title={faq.title} />
              </details>
            )) : <p className={workspace.hint}>No FAQs yet.</p>}
          </div>
        </section>
        <section className={workspace.tile} aria-labelledby="documents-heading">
          <h2 id="documents-heading">Documents</h2>
          <DocumentForm />
          <div className={styles.items}>
            {documents.length ? documents.map((document) => (
              <div key={document.id} className={`${styles.item} ${styles.document}`}>
                <div><strong>{document.title}</strong><p className={workspace.hint}>Indexed</p></div>
                <DeleteSource id={document.id} title={document.title} />
              </div>
            )) : <p className={workspace.hint}>No documents yet.</p>}
          </div>
        </section>
      </div>
    </section>
  );
}
