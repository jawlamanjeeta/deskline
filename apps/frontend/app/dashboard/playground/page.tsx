import VoicePlayground from "../../demo/voice-playground";
import { requireWorkspace } from "../../lib/workspace";
import { redirect } from "next/navigation";

export const metadata = { title: "Voice playground | Deskline" };

export default async function PlaygroundPage({ searchParams }: { searchParams: Promise<{ setup?: string }> }) {
  const { business } = await requireWorkspace();
  if (!business) redirect("/onboarding");
  const { setup } = await searchParams;
  return <VoicePlayground businessName={business.name} firstCall={setup === "complete"} />;
}
