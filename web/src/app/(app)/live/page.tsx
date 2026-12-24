import type { Metadata } from "next";
import { LiveCamera } from "@/features/live/live-camera";

export const metadata: Metadata = { title: "Live Camera" };

export default function LiveCameraPage() {
  return <LiveCamera />;
}
