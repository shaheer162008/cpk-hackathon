import type { Metadata } from "next";
import { Presentation } from "@/features/presentation/presentation";

export const metadata: Metadata = { title: "Presentation" };

export default function PresentationPage() {
  return <Presentation />;
}
