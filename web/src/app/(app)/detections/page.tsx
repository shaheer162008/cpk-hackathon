import type { Metadata } from "next";
import { Detections } from "@/features/detections/detections";

export const metadata: Metadata = { title: "Detections" };

export default function DetectionsPage() {
  return <Detections />;
}
