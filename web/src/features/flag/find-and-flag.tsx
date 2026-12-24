"use client";

import { useState } from "react";
import { CheckIcon, PlusIcon, Trash2Icon, Undo2Icon } from "lucide-react";
import { mutate } from "swr";
import { Page, PageHeader, Panel } from "@/components/page";
import { Plate, PlateText } from "@/components/plate";
import { VehicleName } from "@/components/vehicle-name";
import { VehiclePicture } from "@/components/vehicle-picture";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";
import { toast } from "@/components/ui/toast";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { VehicleSheet } from "@/features/detections/vehicle-sheet";
import { ReportDialog } from "@/features/flag/report-dialog";
import { api, message, useApi } from "@/lib/api";
import { TYPE_NAMES, capital, dayAndTime, makeAndModel } from "@/lib/format";
import type { Alert, Report, Vehicle } from "@/lib/types";
import { cn } from "@/lib/utils";

const refresh = () => mutate((key) => typeof key === "string" && key.startsWith("reports"));

/** The name of a reported vehicle and what else is known: "Suzuki Mehran" and "Car, red". */
function describe(report: Report): { name: string; rest: string } {
  const type = report.vehicle_type && TYPE_NAMES[report.vehicle_type];
  const name = makeAndModel(report);
  const rest = capital([name && type, report.colour].filter(Boolean).join(", "));
  return { name: name ?? type ?? "Vehicle", rest };
}

function ReportName({ report }: { report: Report }) {
  const { name, rest } = describe(report);
  return (
    <span className="flex flex-col gap-0.5">
      <span className="text-base leading-snug font-semibold">{name}</span>
      {rest && <span className="text-muted-foreground">{rest}</span>}
    </span>
  );
}

export function FindAndFlag() {
  const { data, error } = useApi<{ reports: Report[] }>("reports");
  const [reporting, setReporting] = useState(false);
  const [show, setShow] = useState<"searching" | "caught">("searching");
  const [chosen, setChosen] = useState<string>();
  const reports = data?.reports ?? [];
  const listed = reports.filter((r) => r.status === show);
  const report = listed.find((r) => r.report_id === chosen) ?? listed[0];
  const count = (status: Report["status"]) => reports.filter((r) => r.status === status).length;

  return (
    <Page className="h-svh min-h-[40rem]">
      <PageHeader
        title="Find & Flag"
        description="Report a stolen vehicle. Every camera looks for it until you mark it as caught."
      >
        <Button onClick={() => setReporting(true)}>
          <PlusIcon data-icon="inline-start" />
          Report vehicle
        </Button>
      </PageHeader>
      <ToggleGroup
        aria-label="Which reports"
        variant="outline"
        spacing={0}
        value={[show]}
        onValueChange={(value) => value[0] && setShow(value[0] as typeof show)}
      >
        <ToggleGroupItem value="searching" className="px-4! tabular-nums">
          Searching {count("searching")}
        </ToggleGroupItem>
        <ToggleGroupItem value="caught" className="px-4! tabular-nums">
          Caught {count("caught")}
        </ToggleGroupItem>
      </ToggleGroup>
      {!data && !error && <Skeleton className="h-64 w-full" />}
      {(error || (data && listed.length === 0)) && (
        <Panel>
          <Empty className="py-20">
            <EmptyHeader>
              <EmptyTitle>
                {error
                  ? "The reports could not be read"
                  : show === "searching"
                    ? "No vehicle is being searched"
                    : "No vehicle caught yet"}
              </EmptyTitle>
              <EmptyDescription>
                {error
                  ? message(error)
                  : show === "searching"
                    ? "Report one by its number plate, or by make, model and colour."
                    : "Reports you mark as caught are kept here."}
              </EmptyDescription>
            </EmptyHeader>
            {!error && show === "searching" && (
              <EmptyContent>
                <Button onClick={() => setReporting(true)}>Report vehicle</Button>
              </EmptyContent>
            )}
          </Empty>
        </Panel>
      )}
      {report && (
        <div className="grid min-h-0 flex-1 grid-cols-[22rem_minmax(0,1fr)] gap-6 @max-[64rem]:grid-cols-[17rem_minmax(0,1fr)]">
          <ul className="flex min-h-0 flex-col gap-2 overflow-y-auto">
            {listed.map((item) => (
              <li key={item.report_id}>
                <button
                  type="button"
                  aria-pressed={item === report}
                  onClick={() => setChosen(item.report_id)}
                  className={cn(
                    "flex w-full flex-col gap-2 rounded-lg border p-4 text-left text-sm transition-colors outline-none hover:bg-muted focus-visible:border-ring",
                    item === report && "border-black",
                  )}
                >
                  <span className="flex items-center justify-between gap-3">
                    {item.plate ? (
                      <PlateText text={item.plate} size="md" />
                    ) : (
                      <ReportName report={item} />
                    )}
                    <span className="shrink-0 text-xs text-muted-foreground tabular-nums">
                      {item.sightings === 1 ? "Seen once" : `Seen ${item.sightings} times`}
                    </span>
                  </span>
                  {item.plate && <ReportName report={item} />}
                  <span className="text-xs text-muted-foreground">
                    {item.last_seen_at
                      ? `Last at ${item.last_seen_camera}, ${dayAndTime(item.last_seen_at)}`
                      : "Not seen yet"}
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <ReportPanel key={report.report_id} report={report} />
        </div>
      )}
      <ReportDialog open={reporting} onOpenChange={setReporting} />
    </Page>
  );
}

const HANDLED: Record<Alert["status"], string> = {
  open: "Not handled yet",
  confirmed: "Confirmed",
  dismissed: "Not this one",
  past: "Seen before the report",
};

function ReportPanel({ report }: { report: Report }) {
  const { data } = useApi<{ alerts: Alert[] }>(`reports/${report.report_id}/sightings`);
  const [open, setOpen] = useState<Vehicle | null>(null);
  const [busy, setBusy] = useState(false);
  const caught = report.status === "caught";

  async function act(work: () => Promise<unknown>, done: string) {
    setBusy(true);
    try {
      await work();
      await refresh();
      toast.add({ type: "success", title: done });
    } catch (error) {
      toast.add({ type: "error", title: "Nothing was changed", description: message(error) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel>
      <div className="flex items-start justify-between gap-6 border-b p-5">
        <div className="flex min-w-0 flex-col gap-3">
          {report.plate && <PlateText text={report.plate} size="lg" />}
          <div>
            <h2 className="text-xl font-semibold">{describe(report).name}</h2>
            <p className="text-sm">{describe(report).rest}</p>
          </div>
          <p className="text-sm text-muted-foreground tabular-nums">
            Reported {dayAndTime(report.created_at)}
            {report.caught_at && `, caught ${dayAndTime(report.caught_at)}`}
          </p>
          {report.note && <p className="max-w-prose text-sm">{report.note}</p>}
        </div>
        <div className="flex shrink-0 gap-2">
          <Button
            disabled={busy}
            variant={caught ? "outline" : "default"}
            onClick={() =>
              act(
                () => api(`reports/${report.report_id}/caught`, { body: { caught: !caught } }),
                caught ? "Searching again" : "Marked as caught",
              )
            }
          >
            {caught ? (
              <Undo2Icon data-icon="inline-start" />
            ) : (
              <CheckIcon data-icon="inline-start" />
            )}
            {caught ? "Search again" : "Mark as caught"}
          </Button>
          <AlertDialog>
            <AlertDialogTrigger
              render={
                <Button variant="outline" size="icon" aria-label="Delete report" disabled={busy} />
              }
            >
              <Trash2Icon />
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Delete this report?</AlertDialogTitle>
                <AlertDialogDescription>
                  Its sightings and alerts are deleted with it. The vehicle records stay.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Keep report</AlertDialogCancel>
                <AlertDialogAction
                  variant="destructive"
                  onClick={() =>
                    act(
                      () => api(`reports/${report.report_id}`, { method: "DELETE" }),
                      "Report deleted",
                    )
                  }
                >
                  Delete report
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {data?.alerts.length === 0 && (
          <Empty className="py-16">
            <EmptyHeader>
              <EmptyTitle>Not seen yet</EmptyTitle>
              <EmptyDescription>
                An alert appears on every page when a camera sees it.
              </EmptyDescription>
            </EmptyHeader>
          </Empty>
        )}
        <ol className="divide-y">
          {data?.alerts.map(({ alert_id, event, level, status }) => (
            <li key={alert_id}>
              <button
                type="button"
                onClick={() => setOpen(event)}
                className="flex w-full items-center gap-5 px-5 py-3 text-left text-sm transition-colors outline-none hover:bg-muted focus-visible:bg-muted"
              >
                <VehiclePicture
                  path={event.images.vehicle}
                  alt=""
                  className="h-20 w-28"
                  fit="cover"
                />
                <span className="flex flex-1 flex-col gap-1.5">
                  <VehicleName vehicle={event} />
                  <Plate plate={event.plate} />
                </span>
                <span className="flex flex-col">
                  {event.camera_name}
                  <span className="text-xs text-muted-foreground tabular-nums">
                    {dayAndTime(event.last_seen_at)}
                  </span>
                </span>
                <span className="flex w-40 flex-col text-right">
                  {level === "exact" ? "Exact match" : "Possible match"}
                  <span className="text-xs text-muted-foreground">{HANDLED[status]}</span>
                </span>
              </button>
            </li>
          ))}
        </ol>
      </div>
      <VehicleSheet vehicle={open} onClose={() => setOpen(null)} />
    </Panel>
  );
}
