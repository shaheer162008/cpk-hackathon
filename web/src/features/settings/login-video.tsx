"use client";

import { mutate } from "swr";
import { Panel } from "@/components/page";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { toast } from "@/components/ui/toast";
import { api, message } from "@/lib/api";
import type { Camera } from "@/lib/types";

/** The videos that play one time after a login, so that a visitor sees the system work at once. */
export function LoginVideo({ cameras }: { cameras: Camera[] }) {
  async function change(camera: Camera, on: boolean) {
    try {
      await api(`cameras/${camera.camera_id}`, { method: "PATCH", body: { play_at_login: on } });
      await mutate("cameras");
    } catch (problem) {
      toast.add({ type: "error", title: "Nothing was changed", description: message(problem) });
    }
  }

  return (
    <Panel title="After login">
      <div className="flex flex-col gap-4 p-4 text-sm">
        <p className="text-muted-foreground">
          These videos play one time, one after the other, when somebody logs in. Nothing changes if
          a camera is already running.
        </p>
        {cameras
          .filter((camera) => camera.source_kind === "video")
          .map((camera) => (
            <Label key={camera.camera_id} className="flex items-center gap-3 font-normal">
              <Switch
                checked={camera.play_at_login}
                onCheckedChange={(on) => void change(camera, on)}
              />
              {camera.name}
            </Label>
          ))}
      </div>
    </Panel>
  );
}
