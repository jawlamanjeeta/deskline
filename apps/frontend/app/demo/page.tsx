import type { Metadata } from "next";
import VoicePlayground from "./voice-playground";

export const metadata: Metadata = {
  title: "Live voice demo | Deskline",
  description: "Talk to the Deskline voice receptionist.",
};

export default function DemoPage() {
  return <VoicePlayground />;
}
