"use client";

import { useState, type ReactNode } from "react";
import { FlagIcon } from "lucide-react";
import { Plate } from "@/components/plate";
import { VehiclePicture } from "@/components/vehicle-picture";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { ReportDialog } from "@/features/flag/report-dialog";
import { useLive } from "@/features/live/live-provider";
import { TYPE_NAMES, capital, dayAndTime, duration, makeAndModel, percent } from "@/lib/format";
import type { Details, Vehicle } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Everything known about one recorded vehicle. Updates while it is open. */
export function VehicleSheet({
  vehicle,
  onClose,
}: {
  vehicle: Vehicle | null;
  onClose: () => void;
}) {
  const { vehicles } = useLive();
  // The last vehicle stays drawn while the sheet slides out.
  const [shown, setShown] = useState(vehicle);
  if (vehicle && vehicle !== shown) setShown(vehicle);
  const current = vehicles.find((v) => v.event_id === shown?.event_id) ?? shown;
  return (
    <Sheet open={vehicle !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="gap-0 overflow-y-auto data-[side=right]:w-[34rem] data-[side=right]:sm:max-w-none">
        {current && <VehicleDetails key={current.event_id} vehicle={current} />}
      </SheetContent>
    </Sheet>
  );
}

function VehicleDetails({ vehicle }: { vehicle: Vehicle }) {
  const { images, plate, details } = vehicle;
  const type = TYPE_NAMES[vehicle.vehicle_type];
  const name = makeAndModel(details) ?? type;
  const views = [
    { key: "frame", name: "Full frame", path: images.frame },
    { key: "vehicle", name: "Vehicle", path: images.vehicle },
    { key: "marked", name: "Plate marked", path: images.plate_annotated },
    { key: "plate", name: "Plate", path: images.plate },
  ].filter((v): v is { key: string; name: string; path: string } => v.path !== null);
  const [view, setView] = useState("vehicle");
  const [reporting, setReporting] = useState(false);
  const large = views.find((v) => v.key === view) ?? views[0];

  return (
    <>
      <SheetHeader className="px-6 pt-6 pb-4">
        <SheetTitle className="text-2xl leading-8 font-semibold">{name}</SheetTitle>
        <SheetDescription>
          {vehicle.camera_name}
          {vehicle.side && `, ${vehicle.side.toLowerCase()}`}, {dayAndTime(vehicle.first_seen_at)}
        </SheetDescription>
      </SheetHeader>
      <div className="flex flex-col gap-3 px-6">
        <VehiclePicture path={large.path} alt={`${name}, ${large.name}`} className="h-72 w-full" />
        <div className="grid grid-cols-4 gap-2">
          {views.map((v) => (
            <button
              key={v.key}
              type="button"
              onClick={() => setView(v.key)}
              aria-pressed={v.key === large.key}
              className="flex flex-col gap-1.5 text-left text-xs text-muted-foreground outline-none aria-pressed:text-foreground"
            >
              <VehiclePicture
                path={v.path}
                alt=""
                className={cn(
                  "h-18 w-full ring-1 ring-border transition-shadow",
                  v.key === large.key && "ring-2 ring-black",
                )}
              />
              {v.name}
            </button>
          ))}
        </div>
      </div>
      <div className="flex flex-col gap-6 p-6">
        <div className="flex items-center justify-between gap-4">
          <Plate plate={plate} size="md" />
          <Button variant="outline" onClick={() => setReporting(true)}>
            <FlagIcon data-icon="inline-start" />
            Report vehicle
          </Button>
        </div>
        {(vehicle.wrong_way || vehicle.notes.length > 0) && (
          <ul className="flex flex-col gap-1 border-l-2 border-black pl-3 text-sm">
            {vehicle.wrong_way && <li className="font-semibold text-destructive">Wrong way</li>}
            {vehicle.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        )}
        <Facts details={details} type={`${type} ${percent(vehicle.type_confidence)}`} />
        <Rows
          rows={[
            ["First seen", dayAndTime(vehicle.first_seen_at)],
            ["Last seen", dayAndTime(vehicle.last_seen_at)],
            vehicle.times_seen > 1 && ["Seen in this video", `${vehicle.times_seen} times`],
            ["Recorded after", duration(vehicle.delay_ms)],
            [
              "Event ID",
              <span key="id" className="text-xs break-all">
                {vehicle.event_id}
              </span>,
            ],
          ]}
        />
      </div>
      <ReportDialog open={reporting} onOpenChange={setReporting} vehicle={vehicle} />
    </>
  );
}

function Facts({ details, type }: { details: Details; type: string }) {
  const seen = details.status === "done";
  const empty = details.status === "pending" ? "Pending" : "Not available";
  const one = (value: string | null) => (seen && value ? capital(value) : null);
  const list = (values: string[]) => (seen ? capital(values.join(", ")) || "None seen" : empty);
  const main = [
    ["Make", one(details.make)],
    ["Model", one(details.model)],
    ["Colour", one(details.colour)],
  ];
  return (
    <section className="flex flex-col gap-2">
      <div className="flex items-center justify-between">
        <h3 className="text-base font-semibold">Vehicle details</h3>
        {details.sample ? (
          <Badge variant="outline">Sample</Badge>
        ) : (
          details.certainty && (
            <span className="text-xs text-muted-foreground">AI estimate: {details.certainty}</span>
          )
        )}
      </div>
      <dl className="grid grid-cols-3 divide-x rounded-lg border">
        {main.map(([label, value]) => (
          <div key={label} className="flex min-w-0 flex-col gap-0.5 px-4 py-3">
            <dt className="text-xs text-muted-foreground">{label}</dt>
            <dd
              className={cn(
                "wrap-break-word",
                value ? "text-lg leading-snug font-semibold" : "text-sm text-muted-foreground",
              )}
            >
              {value ?? (seen ? "Not visible" : empty)}
            </dd>
          </div>
        ))}
      </dl>
      <Rows
        rows={[
          ["Type", type],
          ["Damage", list(details.damage)],
          ["Decoration", list(details.decoration)],
        ]}
      />
    </section>
  );
}

function Rows({ rows }: { rows: ([string, ReactNode] | false)[] }) {
  return (
    <dl className="divide-y text-sm">
      {rows
        .filter((row) => row !== false)
        .map(([name, value]) => (
          <div key={name} className="grid grid-cols-[9rem_1fr] gap-4 py-2">
            <dt className="text-muted-foreground">{name}</dt>
            <dd className="tabular-nums">{value}</dd>
          </div>
        ))}
    </dl>
  );
}
