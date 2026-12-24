"use client";

import { useState } from "react";
import { mutate } from "swr";
import { Button } from "@/components/ui/button";
import { Panel } from "@/components/page";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { toast } from "@/components/ui/toast";
import { api, message } from "@/lib/api";
import { DIRECTION_NAMES } from "@/lib/format";
import type { Camera, Direction, Side } from "@/lib/types";
import { RoadLines } from "@/features/settings/road-lines";
import { cn } from "@/lib/utils";

const DIRECTIONS = Object.entries(DIRECTION_NAMES).map(([value, label]) => ({ value, label }));

/** The sides of the road, and which way traffic should move on each. */
export function RoadSides({ camera, active }: { camera: Camera; active: boolean }) {
  const [broken, setBroken] = useState(false);

  async function save(change: Partial<Pick<Camera, "sides" | "reverse" | "road_auto">>) {
    try {
      await api(`cameras/${camera.camera_id}`, { method: "PATCH", body: change });
      await mutate("cameras");
    } catch (problem) {
      toast.add({ type: "error", title: "Not saved", description: message(problem) });
    }
  }
  const saveSide = (id: string, change: Partial<Side>) =>
    save({ sides: camera.sides.map((s) => (s.side_id === id ? { ...s, ...change } : s)) });

  return (
    <Panel title="Road sides">
      <div className="relative aspect-video w-full bg-muted">
        {!broken && (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={`/api/pipeline/cameras/${camera.camera_id}/still`}
            alt={`Picture from ${camera.name}`}
            onError={() => setBroken(true)}
            className="size-full object-fill"
          />
        )}
        {broken && (
          <p className="flex h-full items-center justify-center text-sm text-muted-foreground">
            No picture from this camera
          </p>
        )}
        <RoadLines sides={camera.sides} onChange={(sides) => save({ sides })} />
        {camera.sides.map((side) => {
          const x = side.zone.reduce((sum, p) => sum + p[0], 0) / side.zone.length;
          const y = side.zone.reduce((sum, p) => sum + p[1], 0) / side.zone.length;
          return (
            <span
              key={side.side_id}
              style={{ left: `${x * 100}%`, top: `${y * 100}%` }}
              className="pointer-events-none absolute -translate-1/2 rounded bg-black px-2 py-1 text-xs whitespace-nowrap text-white"
            >
              {side.name}
            </span>
          );
        })}
      </div>
      <div className="flex items-center justify-between gap-6 border-t px-4 py-3 text-sm">
        <p className="text-muted-foreground">
          {!camera.road_auto
            ? "These lines were set by hand. Drag a corner to change them."
            : camera.road_vehicles > 0
              ? `Found by itself from ${camera.road_vehicles} vehicles. Drag a corner to change the lines.`
              : "The lines appear by themselves after about 12 vehicles."}
        </p>
        <Button
          variant="outline"
          size="sm"
          className="shrink-0"
          disabled={camera.road_auto && camera.road_vehicles === 0}
          onClick={() => save({ road_auto: true })}
        >
          Find the road again
        </Button>
      </div>
      <ul className="divide-y border-t">
        {camera.sides.map((side) => (
          <li key={side.side_id} className="flex items-center gap-4 px-4 py-3.5 text-sm">
            <span className="flex-1 font-medium">{side.name}</span>
            <span className="text-muted-foreground">Traffic moves</span>
            <Select
              items={DIRECTIONS}
              value={side.direction}
              onValueChange={(value) =>
                value && saveSide(side.side_id, { direction: value as Direction })
              }
            >
              <SelectTrigger aria-label={`Direction of ${side.name}`} className="w-52">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  {DIRECTIONS.map(({ value, label }) => (
                    <SelectItem key={value} value={value}>
                      {label}
                    </SelectItem>
                  ))}
                </SelectGroup>
              </SelectContent>
            </Select>
          </li>
        ))}
        {camera.sides.length === 0 && (
          <li className="px-4 py-3.5 text-sm text-muted-foreground">
            This camera has no separate sides, so the whole picture is watched.
          </li>
        )}
        {camera.source_kind === "video" && (
          <li className="flex items-center gap-4 px-4 py-3.5 text-sm">
            <label
              className={cn(
                "flex flex-1 cursor-pointer items-center gap-3",
                active && "cursor-default opacity-50",
              )}
            >
              <Switch
                checked={camera.reverse}
                disabled={active}
                onCheckedChange={(reverse) => save({ reverse })}
              />
              <span className="flex flex-col">
                <span className="font-medium">Test: play the video backwards</span>
                <span className="text-xs text-muted-foreground">
                  Every vehicle then moves the wrong way, which tests the wrong-way check.
                </span>
              </span>
            </label>
          </li>
        )}
      </ul>
      <p className="border-t px-4 py-3 text-xs text-muted-foreground">
        Vehicles are recorded on every side. One that moves against the direction of its side is
        marked &quot;Wrong Way&quot;.
      </p>
    </Panel>
  );
}
