import type { Alert } from "@/lib/types";

/** One stolen vehicle, however often it was seen. The operator answers it once. */
export type AlertGroup = {
  key: string;
  /** The newest sighting. */
  latest: Alert;
  alerts: Alert[];
  timesSeen: number;
};

/**
 * A plate that matches exactly is the same vehicle each time, so its alerts are one group.
 * Vehicles that only look alike may be different ones, so each stays on its own.
 * The one that has waited longest comes first.
 */
export function groupAlerts(alerts: Alert[]): AlertGroup[] {
  const groups = new Map<string, Alert[]>();
  for (const alert of alerts) {
    const key = alert.level === "exact" ? `report-${alert.report.report_id}` : alert.alert_id;
    groups.set(key, [...(groups.get(key) ?? []), alert]);
  }
  return [...groups]
    .map(([key, list]) => {
      const sorted = list.toSorted((a, b) =>
        a.event.last_seen_at.localeCompare(b.event.last_seen_at),
      );
      return {
        key,
        latest: sorted[sorted.length - 1],
        alerts: sorted,
        timesSeen: list.reduce((sum, a) => sum + a.event.times_seen, 0),
      };
    })
    .toSorted((a, b) => first(a).localeCompare(first(b)));
}

const first = (group: AlertGroup) =>
  group.alerts.reduce(
    (min, a) => (a.created_at < min ? a.created_at : min),
    group.latest.created_at,
  );
