"use client";

import { StatusDot } from "@/components/status-dot";
import { useLive } from "@/features/live/live-provider";
import type { PipelineStatus, ServiceState } from "@/lib/types";

const STATES: Record<PipelineStatus["state"], { name: string; dot: ServiceState }> = {
  idle: { name: "Stopped", dot: "off" },
  starting: { name: "Starting", dot: "starting" },
  running: { name: "Watching", dot: "running" },
  reconnecting: { name: "Reconnecting to", dot: "starting" },
  error: { name: "Stopped by a problem", dot: "error" },
};

export function RunLabel() {
  const { status } = useLive();
  if (!status) return null;
  const { name, dot } = STATES[status.state];
  const active = status.state !== "idle" && status.state !== "error";
  return (
    <span className="flex items-center gap-2 text-sm">
      <StatusDot state={dot} />
      {status.state === "idle" && status.detail ? "Finished" : name} {active && status.camera_name}
    </span>
  );
}
