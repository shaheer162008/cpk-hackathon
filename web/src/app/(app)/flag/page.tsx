import type { Metadata } from "next";
import { FindAndFlag } from "@/features/flag/find-and-flag";

export const metadata: Metadata = { title: "Find & Flag" };

export default function FindAndFlagPage() {
  return <FindAndFlag />;
}
