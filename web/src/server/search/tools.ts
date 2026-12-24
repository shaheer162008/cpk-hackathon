import "server-only";
import { z } from "zod";
import { pipelineFetch, pipelineJson } from "../pipeline";
import type { Report, Stats, Vehicle, VehicleList } from "@/lib/types";
import { Facts } from "./check";
import { GARI_TYPES, colourIn, isMotorcycle } from "./words";

/** The agent only reads. Each tool asks the pipeline service, never the database file. */

/** The model is loose with the form of its arguments. Mending them saves one of its few requests. */
export function mend(input: unknown): unknown {
  if (typeof input !== "object" || input === null || Array.isArray(input)) return input;
  const given = Object.entries(input).filter(
    ([, value]) => value !== null && value !== "" && value !== "null",
  );
  const out = Object.fromEntries(
    given.map(([name, value]) => [
      name,
      value === "true" ? true : value === "false" ? false : (value as unknown),
    ]),
  );
  if (typeof out.vehicle_type === "string") {
    const types = out.vehicle_type.match(/[a-z_]+/g);
    out.vehicle_type = types ?? undefined;
  }
  if (out.limit !== undefined) {
    const limit = Math.round(Number(out.limit));
    out.limit = limit >= 1 ? Math.min(limit, 12) : undefined;
  }
  return out;
}

const Find = z.object({
  text: z.string().max(80).nullish(),
  plate: z.string().max(16).nullish(),
  vehicle_type: z
    .array(z.enum(["car", "two_wheeler", "three_wheeler", "htv", "van", "pickup", "emergency"]))
    .nullish(),
  colour: z.string().max(40).nullish(),
  make: z.string().max(40).nullish(),
  model: z.string().max(40).nullish(),
  plate_status: z.enum(["read", "unclear", "missing"]).nullish(),
  wrong_way: z.boolean().nullish(),
  shows: z.enum(["damage", "decoration"]).nullish(),
  since: z.string().max(40).nullish(),
  until: z.string().max(40).nullish(),
  oldest_first: z.boolean().nullish(),
  limit: z.number().int().min(1).max(12).nullish(),
});
const Look = z.object({ ids: z.array(z.string().max(12)).min(1).max(6) });
const Counts = z.object({ since: z.string().max(40).nullish() });

const nothing = { type: "object", properties: {} };
export const TOOLS = [
  {
    name: "find_vehicles",
    description:
      "Search the recorded vehicles. Every filter is optional and all given filters must match. Newest first. Returns short records and the total count.",
    parameters: {
      type: "object",
      properties: {
        plate: { type: "string", description: "All or part of a number plate, such as T 3855" },
        vehicle_type: {
          type: "array",
          items: {
            type: "string",
            enum: ["car", "two_wheeler", "three_wheeler", "htv", "van", "pickup", "emergency"],
          },
          description:
            "two_wheeler is a motorcycle, three_wheeler a rickshaw, htv a bus or truck. A Hiace is a van.",
        },
        colour: { type: "string", description: "One English colour word, such as red or white" },
        make: { type: "string", description: "Such as Suzuki" },
        model: { type: "string", description: "Such as Mehran" },
        plate_status: { type: "string", enum: ["read", "unclear", "missing"] },
        wrong_way: { type: "boolean", description: "true for vehicles that drove the wrong way" },
        shows: {
          type: "string",
          enum: ["damage", "decoration"],
          description:
            "damage for vehicles with a visible dent, scratch or broken part, decoration for stickers, writing or truck art",
        },
        text: {
          type: "string",
          description: "Free text over plate, colour, make, model, damage and decoration",
        },
        since: { type: "string", description: "Local start time, such as 2026-01-31T17:00" },
        until: { type: "string", description: "Local end time, such as 2026-01-31T20:00" },
        oldest_first: { type: "boolean" },
        limit: { type: "integer", minimum: 1, maximum: 12 },
      },
    },
  },
  {
    name: "look_at_pictures",
    description:
      "See the pictures of up to 6 vehicles by id. Use it only when the records do not answer the question, for example for a sticker, a load, or a colour that is still pending.",
    parameters: {
      type: "object",
      properties: { ids: { type: "array", items: { type: "string" }, maxItems: 6 } },
      required: ["ids"],
    },
  },
  {
    name: "count_vehicles",
    description:
      "Totals by type, plate result, colour and make, and the stolen vehicle reports. Colour and make count all types together: for one type, such as red cars, use the total of find_vehicles.",
    parameters: {
      type: "object",
      properties: { since: { type: "string", description: "Local start time" } },
    },
  },
  {
    name: "stolen_reports",
    description: "Vehicles reported stolen, whether each is caught, and where it was last seen.",
    parameters: nothing,
  },
].map((tool) => ({ type: "function" as const, function: tool }));

const BIKE = "two_wheeler";

export type Picture = { id: string; data: string };
export type ToolAnswer = {
  text: string;
  found?: Vehicle[];
  total?: number;
  pictures?: Picture[];
  did: string;
};

/** Turns the agent's local time into UTC, using the viewer's offset in minutes. */
export function toUtc(local: string, offset: number): string | null {
  const zoned = /(?:Z|[+-]\d\d:?\d\d)$/.test(local);
  const at = new Date(zoned ? local : `${local.length === 10 ? `${local}T00:00` : local}Z`);
  if (Number.isNaN(at.getTime())) return null;
  return new Date(at.getTime() + (zoned ? 0 : offset * 60_000)).toISOString();
}

export function toLocal(utc: string, offset: number): string {
  return new Date(new Date(utc).getTime() - offset * 60_000).toISOString().slice(0, 19);
}

/** 24 December, 7:15 am: the way a person says it, so that the answer reads well. */
function toWords(utc: string, offset: number): string {
  return new Date(new Date(utc).getTime() - offset * 60_000)
    .toLocaleString("en-GB", {
      timeZone: "UTC",
      day: "numeric",
      month: "long",
      hour: "numeric",
      minute: "2-digit",
      hour12: true,
    })
    .replace(" at ", ", ");
}

export class Toolbox {
  /** Short ids are easier for the model to repeat than long ones. */
  readonly seen = new Map<string, Vehicle>();
  /** What the tools said so far. The answer of the model may claim nothing else. */
  readonly facts = new Facts();
  /** The last result in our own words, for when the model's answer cannot be shown. */
  summary: { english: string; urdu: string } | null = null;

  /** `gari` is true when the question says "gari", which means a car and never a motorcycle. */
  constructor(
    private readonly offset: number,
    private readonly gari = false,
  ) {}

  async use(name: string, given: string): Promise<ToolAnswer> {
    let input: unknown;
    try {
      input = JSON.parse(given || "{}");
    } catch {
      return { text: "The arguments are not valid JSON.", did: "Search" };
    }
    const answer = await this.run(name, input);
    if (answer.text.startsWith("{") || answer.text.startsWith("[")) {
      this.facts.learn(JSON.parse(answer.text));
    }
    return answer;
  }

  private async run(name: string, input: unknown): Promise<ToolAnswer> {
    switch (name) {
      case "find_vehicles":
        return this.find(input);
      case "look_at_pictures":
        return this.look(input);
      case "count_vehicles":
        return this.count(input);
      case "stolen_reports":
        return this.reports();
      default:
        return { text: `There is no tool named ${name}.`, did: "Search" };
    }
  }

  private async find(input: unknown): Promise<ToolAnswer> {
    const read = Find.safeParse(mend(input));
    if (!read.success) return { text: z.prettifyError(read.error), did: "Search" };
    const f = read.data;
    const limit = f.limit ?? 8;
    const query = new URLSearchParams({ limit: "200" });
    for (const name of ["plate", "make", "model", "plate_status", "shows"] as const) {
      if (f[name]) query.set(name, f[name]);
    }
    if (f.colour) query.set("colour", colourIn(f.colour) ?? f.colour);
    if (f.text) query.set("q", f.text);
    // The model often forgets the type for "gari", so it is set here. A plate or a vehicle on the
    // wrong way is found whatever its type.
    const gari = this.gari && !f.plate && !f.wrong_way;
    for (const type of gari ? GARI_TYPES : (f.vehicle_type ?? []))
      query.append("vehicle_type", type);
    if (f.wrong_way) query.set("wrong_way", "true");
    if (f.oldest_first) query.set("oldest_first", "true");
    for (const name of ["since", "until"] as const) {
      const at = f[name] && toUtc(f[name], this.offset);
      if (at) query.set(name, at);
    }
    const answer = await pipelineJson<VehicleList>(`/vehicles?${query}`);
    // A car behind a motorcycle can carry the details and the picture of the motorcycle.
    const bikes = !query.has("vehicle_type") || query.getAll("vehicle_type").includes(BIKE);
    const all = answer.vehicles.filter((v) => bikes || !isMotorcycle(v.details.model));
    const total = answer.total - (answer.vehicles.length - all.length);
    const vehicles = all.slice(0, limit);
    const result = {
      total,
      ...(gari && { searched_types: GARI_TYPES }),
      vehicles: vehicles.map((v) => this.brief(v)),
    };
    const did = `Searched the records, ${total} found`;
    this.describe(vehicles, total);
    if (vehicles.length >= 3 || !(f.colour || f.make || f.model || f.text || f.shows)) {
      return { text: JSON.stringify(result), found: vehicles, total, did };
    }
    // Vehicles without details yet cannot match a colour or make. Their pictures can.
    for (const name of ["colour", "make", "model", "shows", "q"]) query.delete(name);
    query.set("details", "pending");
    query.set("limit", "12");
    const pending = await pipelineJson<VehicleList>(`/vehicles?${query}`);
    return {
      text: JSON.stringify({
        ...result,
        not_described_yet: {
          total: pending.total,
          hint: "Colour, make and model of these are not known yet. Look at their pictures before you say that nothing was found.",
          vehicles: pending.vehicles.map((v) => this.brief(v)),
        },
      }),
      found: vehicles,
      total,
      did: pending.total ? `${did}, ${pending.total} without details` : did,
    };
  }

  /** Keeps the counts an answer may give, such as "2 of them are vans", and our own sentence. */
  private describe(vehicles: Vehicle[], total: number) {
    const groups = new Map<string, number>();
    for (const v of vehicles) {
      const { colour, make, model } = v.details;
      for (const group of [v.vehicle_type, v.plate.status, colour, make, model, v.wrong_way]) {
        groups.set(String(group), (groups.get(String(group)) ?? 0) + 1);
      }
    }
    this.facts.count(vehicles.length, ...groups.values());
    const more = total > vehicles.length;
    this.summary = {
      english: `${total === 1 ? "1 vehicle" : `${total || "No"} vehicles`} found.${more ? ` The ${vehicles.length} newest are shown.` : ""}`,
      urdu: total
        ? `${total} ${total === 1 ? "vehicle mili hai" : "vehicles mili hain"}.${more ? ` Sab se nayi ${vehicles.length} neeche hain.` : ""}`
        : "Koi vehicle nahi mili.",
    };
  }

  private brief(v: Vehicle) {
    const id = v.event_id.slice(0, 6);
    this.seen.set(id, v);
    const { details: d } = v;
    return {
      id,
      type: v.vehicle_type,
      type_confidence: v.type_confidence,
      plate: v.plate.text ?? v.plate.status,
      plate_status: v.plate.status,
      seen: toWords(v.last_seen_at, this.offset),
      camera: v.camera_name,
      ...(v.wrong_way && { wrong_way: true }),
      ...(v.notes.length > 0 && { notes: v.notes }),
      details:
        d.status === "done"
          ? {
              colour: d.colour,
              make: d.make,
              model: d.model,
              damage: d.damage,
              decoration: d.decoration,
              ...(d.sample && { sample_data: true }),
            }
          : "pending",
    };
  }

  private async look(input: unknown): Promise<ToolAnswer> {
    const read = Look.safeParse(input);
    if (!read.success) return { text: z.prettifyError(read.error), did: "Look at pictures" };
    const pictures: Picture[] = [];
    for (const id of read.data.ids) {
      const vehicle = this.seen.get(id);
      if (!vehicle) continue;
      // Only the vehicle crop leaves this computer, never the full frame.
      const answer = await pipelineFetch(`/media/${vehicle.images.vehicle}`);
      if (!answer.ok) continue;
      const bytes = Buffer.from(await answer.arrayBuffer());
      pictures.push({ id, data: `data:image/jpeg;base64,${bytes.toString("base64")}` });
    }
    const count = pictures.length;
    return {
      text: count ? "The pictures follow." : "No picture has these ids. Search first.",
      pictures,
      did: `Looked at ${count} ${count === 1 ? "picture" : "pictures"}`,
    };
  }

  private async count(input: unknown): Promise<ToolAnswer> {
    const read = Counts.safeParse(input);
    const since = read.data?.since && toUtc(read.data.since, this.offset);
    const stats = await pipelineJson<Stats>(
      `/stats${since ? `?since=${encodeURIComponent(since)}` : ""}`,
    );
    const { vehicles, wrong_way, by_type, by_plate, by_colour, by_make, by_camera, reports } =
      stats;
    this.summary = {
      english: `${vehicles} vehicles are recorded.`,
      urdu: `${vehicles} vehicles record hui hain.`,
    };
    return {
      text: JSON.stringify({
        vehicles,
        wrong_way,
        by_type,
        by_plate,
        by_colour,
        by_make,
        by_camera,
        reports,
      }),
      did: "Counted the records",
    };
  }

  private async reports(): Promise<ToolAnswer> {
    const { reports } = await pipelineJson<{ reports: Report[] }>("/reports");
    const caught = reports.filter((r) => r.status === "caught").length;
    this.facts.count(reports.length, caught, reports.length - caught);
    this.summary = {
      english: `Reported stolen: ${reports.length}. Caught: ${caught}.`,
      urdu: `Chori ki reports: ${reports.length}. Pakri gayi: ${caught}.`,
    };
    const text = JSON.stringify(
      reports.slice(0, 20).map((r) => ({
        plate: r.plate,
        type: r.vehicle_type,
        colour: r.colour,
        make: r.make,
        model: r.model,
        status: r.status,
        sightings: r.sightings,
        last_seen: r.last_seen_at && toWords(r.last_seen_at, this.offset),
        last_camera: r.last_seen_camera,
      })),
    );
    return { text, did: "Read the stolen vehicle reports" };
  }
}
