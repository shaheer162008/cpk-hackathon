"use client";

import { useState } from "react";
import { Bar, BarChart, CartesianGrid, XAxis, YAxis } from "recharts";
import { Bars } from "@/components/bars";
import { Figure } from "@/components/figure";
import { Page, PageHeader, Panel } from "@/components/page";
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from "@/components/ui/chart";
import { Skeleton } from "@/components/ui/skeleton";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { message, useApi } from "@/lib/api";
import { PLATE_NAMES, TYPE_NAMES, duration, percent } from "@/lib/format";
import type { PlateStatus, Stats, VehicleType } from "@/lib/types";

const PERIODS = [
  { value: "1", name: "Last hour" },
  { value: "24", name: "24 hours" },
  { value: "168", name: "7 days" },
  { value: "all", name: "All" },
];
const config = { count: { label: "Vehicles", color: "var(--chart-1)" } } satisfies ChartConfig;

function start(period: string): string | null {
  return period === "all" ? null : new Date(Date.now() - Number(period) * 3_600_000).toISOString();
}

export function Analytics() {
  const [period, setPeriod] = useState("24");
  const [since, setSince] = useState(() => start("24"));
  const { data, error } = useApi<Stats>(
    since ? `stats?since=${encodeURIComponent(since)}` : "stats",
    { refreshInterval: 5000 },
  );
  return (
    <Page>
      <PageHeader title="Analytics">
        <ToggleGroup
          aria-label="Period"
          variant="outline"
          spacing={0}
          value={[period]}
          onValueChange={([value]) => {
            if (!value) return;
            setPeriod(value);
            setSince(start(value));
          }}
        >
          {PERIODS.map(({ value, name }) => (
            <ToggleGroupItem key={value} value={value} className="px-3.5!">
              {name}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </PageHeader>
      {error && <p role="alert">{message(error)}</p>}
      {!data && !error && <Skeleton className="h-96 w-full" />}
      {data && <Results stats={data} byMinute={period === "1"} />}
    </Page>
  );
}

function rows(counts: Record<string, number>, names?: Record<string, string>) {
  return Object.entries(counts).map(([key, count]) => ({
    name: names?.[key] ?? key[0].toUpperCase() + key.slice(1),
    count,
  }));
}

function Results({ stats, byMinute }: { stats: Stats; byMinute: boolean }) {
  const { reports, by_plate } = stats;
  const share = (part: number, of: number) => (of ? `${Math.round((part / of) * 100)}%` : "0%");
  return (
    <>
      <div className="grid grid-cols-5 divide-x rounded-lg border">
        <Figure value={stats.vehicles} name="Vehicles recorded" />
        <Figure
          value={share(by_plate.read ?? 0, stats.vehicles)}
          name="Plates read"
          note={`${by_plate.read ?? 0} of ${stats.vehicles} vehicles`}
        />
        <Figure
          value={percent(stats.type_confidence) || "–"}
          name="Average type confidence"
          note={stats.plate_confidence ? `Plates ${percent(stats.plate_confidence)}` : undefined}
        />
        <Figure
          value={duration(stats.delay_ms) || "–"}
          name="Average time to a record"
          note={stats.max_delay_ms ? `Longest ${duration(stats.max_delay_ms)}` : undefined}
        />
        <Figure value={stats.wrong_way} name="Wrong way" />
      </div>
      <Panel title={byMinute ? "Vehicles by minute" : "Vehicles by hour"}>
        <TimeChart counts={byMinute ? stats.by_minute : stats.by_hour} byMinute={byMinute} />
      </Panel>
      <Panel title="Stolen vehicles">
        <div className="grid grid-cols-4 divide-x">
          <Figure value={reports.total} name="Reported" />
          <Figure
            value={reports.found}
            name="Found by the system"
            note={`${share(reports.found, reports.total)} of reports`}
          />
          <Figure
            value={reports.caught}
            name="Caught"
            note={`${share(reports.caught, reports.total)} of reports`}
          />
          <Figure
            value={reports.searching}
            name="Still searching"
            note={`${stats.open_alerts} open ${stats.open_alerts === 1 ? "alert" : "alerts"}`}
          />
        </div>
      </Panel>
      <div className="grid grid-cols-4 items-start gap-6 @max-[64rem]:grid-cols-2">
        <Panel title="Types">
          <Bars
            rows={rows(stats.by_type as Record<VehicleType, number>, TYPE_NAMES)}
            empty="No vehicles in this period."
          />
        </Panel>
        <Panel title="Number plates">
          <Bars
            rows={rows(by_plate as Record<PlateStatus, number>, PLATE_NAMES)}
            empty="No vehicles in this period."
          />
        </Panel>
        <Panel title="Colours">
          <Bars rows={rows(stats.by_colour).slice(0, 6)} empty="Pending vehicle details." />
        </Panel>
        <Panel title="Makes and models">
          <Bars rows={rows(stats.by_model).slice(0, 6)} empty="Pending vehicle details." />
        </Panel>
      </div>
    </>
  );
}

function TimeChart({ counts, byMinute }: { counts: Record<string, number>; byMinute: boolean }) {
  const data = Object.entries(counts)
    .map(([key, count]) => ({ at: new Date(byMinute ? `${key}:00Z` : `${key}:00:00Z`), count }))
    .sort((a, b) => a.at.getTime() - b.at.getTime())
    .slice(-60)
    .map(({ at, count }) => ({
      count,
      at: at.toLocaleString("en-GB", {
        hour: "numeric",
        minute: "2-digit",
        hour12: true,
        ...(byMinute ? {} : { day: "numeric", month: "short" }),
      }),
    }));
  if (data.length === 0) {
    return <p className="p-4 text-sm text-muted-foreground">No vehicles in this period.</p>;
  }
  return (
    <ChartContainer config={config} className="aspect-auto h-56 w-full p-4 pl-0">
      <BarChart data={data} accessibilityLayer>
        <CartesianGrid vertical={false} />
        <XAxis dataKey="at" tickLine={false} axisLine={false} tickMargin={8} minTickGap={40} />
        <YAxis allowDecimals={false} tickLine={false} axisLine={false} width={48} />
        <ChartTooltip cursor={{ fill: "var(--muted)" }} content={<ChartTooltipContent />} />
        <Bar
          dataKey="count"
          fill="var(--color-count)"
          radius={[3, 3, 0, 0]}
          maxBarSize={40}
          isAnimationActive={false}
        />
      </BarChart>
    </ChartContainer>
  );
}
