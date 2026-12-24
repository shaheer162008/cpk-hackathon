"use client";

import Link from "next/link";
import { Bars } from "@/components/bars";
import { Figure } from "@/components/figure";
import { Page, PageHeader, Panel } from "@/components/page";
import { Button } from "@/components/ui/button";
import { LiveEntries } from "@/features/dashboard/live-entries";
import { isWatching, useLive } from "@/features/live/live-provider";
import { RunLabel } from "@/features/live/run-label";
import { ChatPanel } from "@/features/search/chat-box";
import { useApi } from "@/lib/api";
import { TYPE_NAMES, duration, percent } from "@/lib/format";
import type { Stats, VehicleType } from "@/lib/types";

export function Dashboard() {
  const { status } = useLive();
  const watching = isWatching(status);
  const run = status?.run_id;
  const { data } = useApi<Stats>(run ? `stats?run_id=${run}` : "stats", {
    refreshInterval: watching ? 2000 : 0,
  });
  const types = Object.entries(data?.by_type ?? {}) as [VehicleType, number][];
  return (
    <Page className="h-svh min-h-[56rem] pb-7">
      <PageHeader title="Dashboard">
        <RunLabel />
      </PageHeader>
      <div className="grid shrink-0 grid-cols-5 divide-x rounded-lg border">
        <Figure value={data?.vehicles ?? 0} name="Vehicles recorded" />
        <Figure
          value={data?.by_plate.read ?? 0}
          name="Plates read"
          note={
            data
              ? `${data.by_plate.unclear ?? 0} unclear, ${data.by_plate.missing ?? 0} without a plate`
              : undefined
          }
        />
        <Figure
          value={percent(data?.type_confidence) || "–"}
          name="Type confidence"
          note={data?.plate_confidence ? `Plates ${percent(data.plate_confidence)}` : undefined}
        />
        <Figure
          value={(watching && duration(status?.delay_ms)) || "–"}
          name="Live delay"
          note={watching ? `${status?.fps.toFixed(0)} pictures a second` : "Not running"}
        />
        <Figure
          value={data?.reports.searching ?? 0}
          name="Stolen vehicles searched"
          note={data ? `${data.reports.caught} caught` : undefined}
        />
      </div>
      <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1.35fr)_minmax(24rem,1fr)] gap-6 @max-[64rem]:grid-cols-[minmax(0,1.5fr)_minmax(18rem,1fr)]">
        <div className="flex min-h-0 flex-col gap-6">
          <ChatPanel className="min-h-0 flex-1" />
          <Panel title="Vehicle types" className="shrink-0">
            <Bars
              rows={types.map(([type, count]) => ({ name: TYPE_NAMES[type], count }))}
              empty="No vehicles in this run yet."
            />
          </Panel>
        </div>
        <Panel
          title="Live entries"
          action={
            <Button
              variant="ghost"
              size="sm"
              nativeButton={false}
              render={<Link href="/detections" />}
            >
              All detections
            </Button>
          }
        >
          <div className="min-h-0 flex-1 scroll-quiet">
            <LiveEntries />
          </div>
        </Panel>
      </div>
    </Page>
  );
}
