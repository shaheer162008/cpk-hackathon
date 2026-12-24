"use client";

import { useState } from "react";
import Link from "next/link";
import { Confidence, Plate } from "@/components/plate";
import { VehicleLabels } from "@/components/vehicle-labels";
import { VehiclePicture } from "@/components/vehicle-picture";
import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty";
import { VehicleSheet } from "@/features/detections/vehicle-sheet";
import { isWatching, useLive } from "@/features/live/live-provider";
import { TYPE_NAMES, duration, time } from "@/lib/format";
import type { Vehicle } from "@/lib/types";

/** Vehicles as they are recorded, newest first. */
export function LiveEntries() {
  const { vehicles, status } = useLive();
  const [open, setOpen] = useState<Vehicle | null>(null);
  if (vehicles.length === 0) {
    const watching = isWatching(status) || status?.state === "starting";
    return (
      <Empty className="h-full">
        <EmptyHeader>
          <EmptyTitle>{watching ? "Waiting for the first vehicle" : "No vehicles yet"}</EmptyTitle>
          <EmptyDescription>
            {watching
              ? "Vehicles appear here as soon as the camera sees them."
              : "Choose a camera or a video in Settings, then start the pipeline."}
          </EmptyDescription>
        </EmptyHeader>
        {!watching && (
          <EmptyContent>
            <Button nativeButton={false} render={<Link href="/settings" />}>
              Open Settings
            </Button>
          </EmptyContent>
        )}
      </Empty>
    );
  }
  return (
    <>
      <ul className="@container divide-y">
        {vehicles.map((vehicle) => (
          <li key={vehicle.event_id} className="animate-arrive">
            <button
              type="button"
              onClick={() => setOpen(vehicle)}
              className="flex w-full items-center gap-4 px-4 py-3 text-left @max-[22rem]:flex-wrap @max-[22rem]:gap-x-3 @max-[22rem]:gap-y-1 transition-colors outline-none hover:bg-muted focus-visible:bg-muted"
            >
              <VehiclePicture
                path={vehicle.images.vehicle}
                alt=""
                className="h-16 w-20 @max-[22rem]:size-14"
                fit="cover"
              />
              <span className="flex min-w-0 flex-1 flex-col gap-1.5">
                <span className="flex items-baseline gap-2 text-sm font-medium">
                  {TYPE_NAMES[vehicle.vehicle_type]}
                  <Confidence value={vehicle.type_confidence} />
                </span>
                <Plate plate={vehicle.plate} />
                <VehicleLabels vehicle={vehicle} />
              </span>
              <span className="flex shrink-0 flex-col items-end gap-1 text-xs @max-[22rem]:w-full @max-[22rem]:flex-row @max-[22rem]:gap-2 @max-[22rem]:pl-17 text-muted-foreground tabular-nums">
                <span className="text-foreground">{time(vehicle.first_seen_at)}</span>
                <span title="Time from the camera picture to this record">
                  after {duration(vehicle.delay_ms)}
                </span>
              </span>
            </button>
          </li>
        ))}
      </ul>
      <VehicleSheet vehicle={open} onClose={() => setOpen(null)} />
    </>
  );
}
