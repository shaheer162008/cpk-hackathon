import { expect, test } from "vitest";
import type { Alert } from "@/lib/types";
import { groupAlerts } from "./groups";

const alert = (id: string, report: string, level: Alert["level"], at: string, times = 1) =>
  ({
    alert_id: id,
    level,
    created_at: at,
    report: { report_id: report },
    event: { event_id: id, last_seen_at: at, times_seen: times },
  }) as Alert;

test("the same stolen vehicle is one group with its newest sighting", () => {
  const groups = groupAlerts([
    alert("b", "r1", "exact", "2026-01-01T10:05:00Z", 2),
    alert("a", "r1", "exact", "2026-01-01T10:00:00Z"),
  ]);
  expect(groups).toHaveLength(1);
  expect(groups[0].latest.alert_id).toBe("b");
  expect(groups[0].timesSeen).toBe(3);
});

test("vehicles that only look alike stay apart, the longest waiting first", () => {
  const groups = groupAlerts([
    alert("c", "r2", "possible", "2026-01-01T10:09:00Z"),
    alert("b", "r2", "possible", "2026-01-01T10:05:00Z"),
    alert("a", "r1", "exact", "2026-01-01T10:07:00Z"),
  ]);
  expect(groups.map((g) => g.latest.alert_id)).toEqual(["b", "a", "c"]);
});
