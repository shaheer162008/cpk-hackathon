import { cn } from "@/lib/utils";
import type { ServiceState } from "@/lib/types";

export const STATE_NAMES: Record<ServiceState, string> = {
  off: "Off",
  ready: "Ready",
  starting: "Starting",
  running: "Running",
  error: "Problem",
};

export function StatusDot({ state, className }: { state: ServiceState; className?: string }) {
  return (
    <span
      aria-hidden
      className={cn(
        "size-2 shrink-0 rounded-full border transition-colors duration-200",
        state === "off" && "border-current bg-transparent opacity-50",
        state === "ready" && "border-ok bg-transparent",
        state === "starting" && "animate-pulse border-busy bg-busy",
        state === "running" && "border-ok bg-ok",
        state === "error" && "border-destructive bg-destructive",
        className,
      )}
    />
  );
}
