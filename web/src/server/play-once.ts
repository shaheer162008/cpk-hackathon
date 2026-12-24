import "server-only";
import type { PipelineStatus } from "@/lib/types";
import { pipelineJson } from "./pipeline";

/**
 * Plays the login video one time. It changes nothing when a camera or video already runs. A
 * pipeline that does not answer must never keep somebody from logging in.
 */
export async function playOnce(): Promise<boolean> {
  try {
    const status = await pipelineJson<PipelineStatus>("pipeline/play-once", {
      method: "POST",
      signal: AbortSignal.timeout(3000),
    });
    return status.state !== "idle" && status.state !== "error";
  } catch {
    return false;
  }
}
