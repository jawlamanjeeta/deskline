import { cookies } from "next/headers";
import { backendRequest, sessionCookie } from "../../../lib/workspace";

const headers = { "Cache-Control": "no-store" };

export async function POST(request: Request) {
  const mediaType = request.headers.get("content-type")?.split(";", 1)[0].toLowerCase();
  if (mediaType !== "application/json") {
    return Response.json({ detail: "Send an application/json request." }, { status: 415, headers });
  }
  const token = (await cookies()).get(sessionCookie)?.value;
  if (!token) return Response.json({ detail: "Sign in to start a workspace call." }, { status: 401, headers });
  const body = await request.json().catch(() => null);
  if (body?.save_transcript !== true) {
    return Response.json({ detail: "Agree to save the transcript before starting." }, { status: 422, headers });
  }

  try {
    const response = await backendRequest("/api/voice/workspace-token", { method: "POST", token, body: { save_transcript: true } });
    return Response.json(await response.json(), { status: response.status, headers });
  } catch {
    return Response.json({ detail: "The workspace voice service is unavailable." }, { status: 503, headers });
  }
}
