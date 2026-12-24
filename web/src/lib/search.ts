import type { ReportInput, Vehicle } from "./types";

/** What the search route sends, one JSON object a line. */
export type SearchEvent =
  | { kind: "step"; text: string }
  | { kind: "answer"; text: string; vehicles: Vehicle[] }
  | { kind: "error"; text: string; vehicles: Vehicle[] };

/** The fields of a report that the AI filled in. The operator checks and submits them. */
export type ReportDraft = Required<Omit<ReportInput, "event_id">>;

export type ReportDraftAnswer = { draft: ReportDraft; problem: string | null };
