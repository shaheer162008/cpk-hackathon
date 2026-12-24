"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { CheckIcon, ChevronDownIcon, XIcon } from "lucide-react";
import { PlateText } from "@/components/plate";
import { VehiclePicture } from "@/components/vehicle-picture";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { toast } from "@/components/ui/toast";
import { chime } from "@/features/alerts/chime";
import { groupAlerts, type AlertGroup } from "@/features/alerts/groups";
import { VehicleSheet } from "@/features/detections/vehicle-sheet";
import { useLive } from "@/features/live/live-provider";
import { api, message } from "@/lib/api";
import { TYPE_NAMES, capital, dayAndTime, makeAndModel, percent, time } from "@/lib/format";
import { soundIsOn } from "@/lib/preferences";
import { useLeaving } from "@/lib/use-leaving";
import { cn } from "@/lib/utils";

/**
 * Stolen vehicles that nobody has answered yet, on every page. One is open in full, the others
 * wait as rows under it. Answering one opens the next.
 */
export function AlertRail() {
  const { alerts } = useLive();
  const groups = useMemo(() => groupAlerts(alerts), [alerts]);
  const shown = useLeaving(groups);
  const [chosen, setChosen] = useState<string>();
  const open = groups.find((g) => g.key === chosen) ?? groups[0];
  useChime(groups);

  return (
    <aside
      aria-label="Stolen vehicle alerts"
      className={cn(
        "sticky top-0 h-svh shrink-0 overflow-hidden bg-destructive text-white transition-[width] duration-300 ease-out",
        groups.length > 0 ? "w-88" : "w-0",
      )}
    >
      {shown.length > 0 && (
        <div className="flex h-full w-88 flex-col">
          <h2
            aria-live="assertive"
            className="shrink-0 px-5 pt-7 pb-4 text-xl font-medium tracking-tight tabular-nums"
          >
            {groups.length > 1 ? `${groups.length} stolen vehicles seen` : "Stolen vehicle seen"}
          </h2>
          <ul className="scroll-quiet min-h-0 flex-1 pb-8">
            {shown.map(({ item, leaving }) => (
              <AlertItem
                key={item.key}
                group={item}
                open={item.key === open?.key}
                leaving={leaving}
                onOpen={() => setChosen(item.key)}
              />
            ))}
          </ul>
        </div>
      )}
    </aside>
  );
}

function AlertItem({
  group,
  open,
  leaving,
  onOpen,
}: {
  group: AlertGroup;
  open: boolean;
  leaving: boolean;
  onOpen: () => void;
}) {
  const { event, report, level } = group.latest;
  const [busy, setBusy] = useState(false);
  const [details, setDetails] = useState(false);
  const plate = event.plate.text ?? report.plate;
  const name = makeAndModel(event.details);

  async function answer(status: "confirmed" | "dismissed") {
    setBusy(true);
    try {
      await Promise.all(group.alerts.map((a) => api(`alerts/${a.alert_id}`, { body: { status } })));
    } catch (error) {
      toast.add({ type: "error", title: "The alert is still open", description: message(error) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <li
      className={cn(
        "grid border-t border-white/25 transition-[grid-template-rows,opacity] duration-300 ease-out",
        leaving ? "grid-rows-[0fr] opacity-0" : "animate-arrive grid-rows-[1fr]",
      )}
    >
      <div className="min-h-0 overflow-hidden">
        <button
          type="button"
          aria-expanded={open}
          onClick={onOpen}
          className="flex w-full items-center gap-3 px-5 py-3 text-left transition-colors duration-200 outline-none enabled:hover:bg-black/10 focus-visible:bg-black/15"
        >
          <VehiclePicture
            path={event.images.vehicle}
            alt=""
            fit="cover"
            className={cn(
              "h-12 bg-black/25 transition-[width,opacity] duration-300 ease-out",
              open ? "w-0 opacity-0" : "w-14",
            )}
          />
          <span className={cn("flex min-w-0 flex-1 flex-col gap-1.5", open && "-ml-3")}>
            {plate ? (
              <PlateText text={plate} size={open ? "md" : "sm"} />
            ) : (
              <span className="text-sm font-medium">
                {name ?? TYPE_NAMES[event.vehicle_type]}, no plate read
              </span>
            )}
            {plate && name && (
              <span className={cn("truncate font-semibold", open ? "text-lg" : "text-sm")}>
                {name}
              </span>
            )}
            <span className="text-xs tabular-nums">
              {group.timesSeen > 1
                ? `Seen ${group.timesSeen} times, last at ${time(event.last_seen_at)}`
                : `Seen at ${time(event.last_seen_at)}`}
            </span>
          </span>
          <ChevronDownIcon
            className={cn(
              "size-4 shrink-0 transition-transform duration-300 ease-out",
              open && "rotate-180 opacity-0",
            )}
          />
        </button>
        <div
          inert={!open}
          className={cn(
            "grid transition-[grid-template-rows,opacity] duration-300 ease-out",
            open ? "grid-rows-[1fr]" : "grid-rows-[0fr] opacity-0",
          )}
        >
          <div className="min-h-0 overflow-hidden">
            <div className="flex flex-col gap-4 px-5 pt-1 pb-5">
              <button
                type="button"
                onClick={() => setDetails(true)}
                aria-label="Show all pictures of this vehicle"
                className="rounded-md outline-none focus-visible:ring-3 focus-visible:ring-white"
              >
                <VehiclePicture
                  path={event.images.vehicle}
                  alt={TYPE_NAMES[event.vehicle_type]}
                  className="h-44 w-full bg-black/25"
                />
              </button>
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm [&_dd]:text-right [&_dd]:font-medium">
                <dt>Match</dt>
                <dd>{level === "exact" ? "Exact plate" : "Possible, check the picture"}</dd>
                {level === "possible" && report.plate && (
                  <>
                    <dt>Reported plate</dt>
                    <dd>{report.plate}</dd>
                  </>
                )}
                <dt>Plate confidence</dt>
                <dd className="tabular-nums">{percent(event.plate.confidence) || "Not read"}</dd>
                <dt>Type</dt>
                <dd className="tabular-nums">
                  {TYPE_NAMES[event.vehicle_type]} {percent(event.type_confidence)}
                </dd>
                {event.details.colour && (
                  <>
                    <dt>Colour</dt>
                    <dd>{capital(event.details.colour)}</dd>
                  </>
                )}
                <dt>Camera</dt>
                <dd className="truncate">{event.camera_name}</dd>
                <dt>Last seen</dt>
                <dd className="tabular-nums">{dayAndTime(event.last_seen_at)}</dd>
              </dl>
              {report.note && <p className="text-sm wrap-break-word">{report.note}</p>}
              <div className="grid grid-cols-2 gap-2">
                <Button
                  disabled={busy}
                  onClick={() => answer("confirmed")}
                  className="h-10 bg-white text-black hover:bg-neutral-200"
                >
                  {busy ? (
                    <Spinner data-icon="inline-start" />
                  ) : (
                    <CheckIcon data-icon="inline-start" />
                  )}
                  Confirm match
                </Button>
                <Button
                  disabled={busy}
                  onClick={() => answer("dismissed")}
                  className="h-10 border-white/60 bg-transparent text-white hover:bg-white/15"
                >
                  <XIcon data-icon="inline-start" />
                  Not this one
                </Button>
              </div>
            </div>
          </div>
        </div>
      </div>
      <VehicleSheet vehicle={details ? event : null} onClose={() => setDetails(false)} />
    </li>
  );
}

/** A soft sound for each stolen vehicle that was not on the list a moment ago. */
function useChime(groups: AlertGroup[]) {
  const known = useRef<Set<string> | null>(null);
  useEffect(() => {
    const before = known.current;
    known.current = new Set(groups.map((g) => g.key));
    if (before && groups.some((g) => !before.has(g.key)) && soundIsOn()) chime();
  }, [groups]);
}
