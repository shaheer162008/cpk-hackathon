"use client";

import { mutate } from "swr";
import { Panel } from "@/components/page";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { toast } from "@/components/ui/toast";
import { api, message } from "@/lib/api";
import type { Camera } from "@/lib/types";

/** Which video plays one time after a login, so that a visitor sees the system work at once. */
export function LoginVideo({ cameras }: { cameras: Camera[] }) {
  const videos = cameras.filter((c) => c.source_kind === "video");
  const current = videos.find((c) => c.play_at_login);
  const items = [
    ...videos.map((c) => ({ value: c.camera_id, label: c.name })),
    { value: "", label: "No video" },
  ];

  async function choose(id: string) {
    const camera = id || current?.camera_id;
    if (!camera) return;
    try {
      await api(`cameras/${camera}`, { method: "PATCH", body: { play_at_login: id !== "" } });
      await mutate("cameras");
    } catch (problem) {
      toast.add({ type: "error", title: "Nothing was changed", description: message(problem) });
    }
  }

  return (
    <Panel title="After login">
      <div className="flex flex-col items-start gap-3 p-4 text-sm">
        <p className="text-muted-foreground">
          This video plays one time when somebody logs in, unless a camera is already running.
        </p>
        <Select
          items={items}
          value={current?.camera_id ?? ""}
          onValueChange={(value) => void choose(value ?? "")}
        >
          <SelectTrigger aria-label="Video that plays after login" className="w-full max-w-80">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {items.map((item) => (
                <SelectItem key={item.value} value={item.value}>
                  {item.label}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </div>
    </Panel>
  );
}
