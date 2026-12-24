"use client";

import { useDeferredValue, useEffect, useState } from "react";
import { ChevronLeftIcon, ChevronRightIcon, SearchIcon, XIcon } from "lucide-react";
import { Page, PageHeader, Panel } from "@/components/page";
import { Confidence, Plate } from "@/components/plate";
import { VehicleLabels } from "@/components/vehicle-labels";
import { VehiclePicture } from "@/components/vehicle-picture";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { VehicleSheet } from "@/features/detections/vehicle-sheet";
import { useLive } from "@/features/live/live-provider";
import { message, useApi } from "@/lib/api";
import { TYPE_NAMES, VEHICLE_TYPES, dayAndTime, duration } from "@/lib/format";
import type { Vehicle, VehicleList } from "@/lib/types";

const PAGE = 25;

const TYPES = [
  { value: "", label: "All types" },
  ...VEHICLE_TYPES.map((value) => ({ value: value as string, label: TYPE_NAMES[value] })),
];
const PLATES = [
  { value: "", label: "All plates" },
  { value: "read", label: "Plate read" },
  { value: "unclear", label: "Plate unclear" },
  { value: "missing", label: "No plate" },
];
const WAYS = [
  { value: "", label: "Both ways" },
  { value: "true", label: "Wrong way only" },
];
const PERIODS = [
  { value: "", label: "Any time" },
  { value: "1", label: "Last hour" },
  { value: "24", label: "Last 24 hours" },
  { value: "168", label: "Last 7 days" },
];

const NOTHING = { q: "", vehicle_type: "", plate_status: "", wrong_way: "", hours: "" };

export function Detections() {
  const { vehicles: live } = useLive();
  const [filters, setFilters] = useState(NOTHING);
  const [since, setSince] = useState<string>();
  const [page, setPage] = useState(0);
  const [open, setOpen] = useState<Vehicle | null>(null);
  const q = useDeferredValue(filters.q.trim());

  const query = new URLSearchParams({ limit: String(PAGE), offset: String(page * PAGE) });
  if (q) query.set("q", q);
  if (filters.vehicle_type) query.set("vehicle_type", filters.vehicle_type);
  if (filters.plate_status) query.set("plate_status", filters.plate_status);
  if (filters.wrong_way) query.set("wrong_way", filters.wrong_way);
  if (since) query.set("since", since);
  const { data, error, isLoading, mutate } = useApi<VehicleList>(`vehicles?${query}`);

  // New vehicles are read again from the database, so that filters and pages stay right.
  const newest = live[0]?.event_id;
  useEffect(() => {
    if (!newest || page > 0) return;
    const timer = setTimeout(() => void mutate(), 400);
    return () => clearTimeout(timer);
  }, [newest, page, mutate]);

  function change(part: Partial<typeof NOTHING>) {
    setFilters({ ...filters, ...part });
    if (part.hours !== undefined) {
      const hours = Number(part.hours);
      setSince(hours ? new Date(Date.now() - hours * 3_600_000).toISOString() : undefined);
    }
    setPage(0);
  }

  const filtered = Object.values(filters).some(Boolean);
  const total = data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE));
  return (
    <Page>
      <PageHeader
        title="Detections"
        description={
          data && `${total.toLocaleString("en")} ${total === 1 ? "vehicle" : "vehicles"}`
        }
      />
      <div className="flex flex-wrap items-center gap-2">
        <InputGroup className="w-72 @max-[64rem]:w-44">
          <InputGroupAddon>
            <SearchIcon />
          </InputGroupAddon>
          <InputGroupInput
            type="search"
            aria-label="Search vehicles"
            placeholder="Plate, make, colour"
            value={filters.q}
            onChange={(e) => change({ q: e.target.value })}
          />
        </InputGroup>
        <Choice
          label="Type"
          items={TYPES}
          value={filters.vehicle_type}
          onChange={(v) => change({ vehicle_type: v })}
        />
        <Choice
          label="Plate"
          items={PLATES}
          value={filters.plate_status}
          onChange={(v) => change({ plate_status: v })}
        />
        <Choice
          label="Direction"
          items={WAYS}
          value={filters.wrong_way}
          onChange={(v) => change({ wrong_way: v })}
        />
        <Choice
          label="Time"
          items={PERIODS}
          value={filters.hours}
          onChange={(v) => change({ hours: v })}
        />
        {filtered && (
          <Button
            variant="ghost"
            onClick={() => {
              setFilters(NOTHING);
              setSince(undefined);
              setPage(0);
            }}
          >
            <XIcon data-icon="inline-start" />
            Clear filters
          </Button>
        )}
      </div>
      <Panel>
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent [&>th]:h-11 [&>th]:px-4">
              <TableHead className="w-28">Vehicle</TableHead>
              <TableHead>Type</TableHead>
              <TableHead>Number plate</TableHead>
              <TableHead>Details</TableHead>
              <TableHead className="@max-[64rem]:hidden">Camera</TableHead>
              <TableHead className="text-right">Seen</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading &&
              !data &&
              Array.from({ length: 8 }, (_, i) => (
                <TableRow key={i}>
                  <TableCell colSpan={6} className="px-4 py-3">
                    <Skeleton className="h-14 w-full" />
                  </TableCell>
                </TableRow>
              ))}
            {data?.vehicles.map((vehicle) => (
              <TableRow
                key={vehicle.event_id}
                onClick={() => setOpen(vehicle)}
                className="cursor-pointer [&>td]:px-4 [&>td]:py-3"
              >
                <TableCell>
                  <button
                    type="button"
                    aria-label={`Show ${TYPE_NAMES[vehicle.vehicle_type]} ${vehicle.plate.text ?? ""}`}
                    className="block rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring"
                  >
                    <VehiclePicture
                      path={vehicle.images.vehicle}
                      alt=""
                      className="h-14 w-20"
                      fit="cover"
                    />
                  </button>
                </TableCell>
                <TableCell className="whitespace-normal">
                  <span className="flex flex-col gap-1">
                    <span className="flex items-baseline gap-2 font-medium">
                      {TYPE_NAMES[vehicle.vehicle_type]}
                      <Confidence value={vehicle.type_confidence} />
                    </span>
                    <VehicleLabels vehicle={vehicle} />
                  </span>
                </TableCell>
                <TableCell>
                  <Plate plate={vehicle.plate} />
                </TableCell>
                <TableCell className="whitespace-normal">
                  <DetailsText vehicle={vehicle} />
                </TableCell>
                <TableCell className="@max-[64rem]:hidden">
                  <span className="flex flex-col">
                    {vehicle.camera_name}
                    <span className="text-xs text-muted-foreground">{vehicle.side}</span>
                  </span>
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  <span className="flex flex-col">
                    {dayAndTime(vehicle.first_seen_at)}
                    <span className="text-xs text-muted-foreground">
                      recorded after {duration(vehicle.delay_ms)}
                    </span>
                  </span>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {(error || data?.total === 0) && (
          <Empty className="py-16">
            <EmptyHeader>
              <EmptyTitle>
                {error
                  ? "The records could not be read"
                  : filtered
                    ? "No vehicle matches"
                    : "No vehicles yet"}
              </EmptyTitle>
              <EmptyDescription>
                {error
                  ? message(error)
                  : filtered
                    ? "Try fewer filters, or part of the plate."
                    : "Start the pipeline from Settings. Every vehicle it sees is listed here."}
              </EmptyDescription>
            </EmptyHeader>
          </Empty>
        )}
      </Panel>
      {pages > 1 && (
        <nav
          aria-label="Pages"
          className="flex items-center justify-end gap-3 text-sm tabular-nums"
        >
          Page {page + 1} of {pages}
          <Button
            variant="outline"
            size="icon"
            aria-label="Previous page"
            disabled={page === 0}
            onClick={() => setPage(page - 1)}
          >
            <ChevronLeftIcon />
          </Button>
          <Button
            variant="outline"
            size="icon"
            aria-label="Next page"
            disabled={page + 1 >= pages}
            onClick={() => setPage(page + 1)}
          >
            <ChevronRightIcon />
          </Button>
        </nav>
      )}
      <VehicleSheet vehicle={open} onClose={() => setOpen(null)} />
    </Page>
  );
}

function DetailsText({ vehicle }: { vehicle: Vehicle }) {
  const { status, colour, make, model, sample } = vehicle.details;
  if (status === "pending") return <span className="text-muted-foreground">Pending</span>;
  if (status === "failed") return <span className="text-muted-foreground">Not available</span>;
  const text = [colour, make, model].filter(Boolean).join(" ");
  return (
    <span className="flex items-center gap-2">
      <span className="first-letter:uppercase">{text || "Not visible"}</span>
      {sample && <Badge variant="outline">Sample</Badge>}
    </span>
  );
}

function Choice({
  label,
  items,
  value,
  onChange,
}: {
  label: string;
  items: { value: string; label: string }[];
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <Select items={items} value={value} onValueChange={(v) => onChange(v ?? "")}>
      <SelectTrigger aria-label={label} className="min-w-36 @max-[64rem]:min-w-0">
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
  );
}
