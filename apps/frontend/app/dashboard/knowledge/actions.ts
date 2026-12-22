"use server";

import { revalidatePath } from "next/cache";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { backendRequest, sessionCookie } from "../../lib/workspace";

type State = { error?: string; saved?: string };
const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i;

async function write(path: string, method: string, body: unknown, saved: string): Promise<State> {
  const token = (await cookies()).get(sessionCookie)?.value;
  if (!token) redirect("/sign-in");
  const response = await backendRequest(`/api/knowledge/${path}`, { token, method, body }).catch(() => null);
  if (response?.status === 401) redirect("/sign-in");
  if (!response?.ok) {
    const detail = (await response?.json().catch(() => null))?.detail;
    return { error: typeof detail === "string" ? detail : "Could not save that change. Check the fields and try again." };
  }
  revalidatePath("/dashboard/knowledge");
  return { saved };
}

export async function saveFAQ(_state: State, form: FormData): Promise<State> {
  const id = String(form.get("id") ?? "");
  if (id && !uuid.test(id)) return { error: "Invalid FAQ." };
  return write(id ? `faqs/${id}` : "faqs", id ? "PUT" : "POST",
    { question: form.get("question"), answer: form.get("answer") }, "FAQ saved");
}

export async function uploadDocument(_state: State, form: FormData): Promise<State> {
  const file = form.get("file");
  if (!(file instanceof File) || !/\.(txt|md)$/i.test(file.name) || !file.size || file.size > 128 * 1024) {
    return { error: "Choose a .txt or .md file up to 128 KB." };
  }
  let content: string;
  try {
    content = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
  } catch {
    return { error: "Save the document as UTF-8 text and try again." };
  }
  if (!content.trim()) return { error: "The document is empty." };
  return write("documents", "POST", { filename: file.name, content }, "Document uploaded and indexed");
}

export async function removeSource(_state: State, form: FormData): Promise<State> {
  const id = String(form.get("id") ?? "");
  if (!uuid.test(id)) return { error: "Invalid knowledge source." };
  return write(`sources/${id}`, "DELETE", undefined, "Source removed");
}
