import "server-only";
import type { Vehicle, VehicleList, VehicleType } from "@/lib/types";
import { pipelineJson } from "../pipeline";

const TYPES: [RegExp, VehicleType][] = [
  [/\b(bikes?|motor\s?(cycles?|bikes?)|two.?wheelers?)\b/i, "two_wheeler"],
  [/\b(rick?shaws?|riksha|qingqi|chingchi|three.?wheelers?)\b/i, "three_wheeler"],
  [/\b(vans?|hi\s?ace|hi\s?roof|wagon)\b/i, "van"],
  [/\b(trucks?|bus(es)?)\b/i, "htv"],
  [/\b(pick\s?ups?)\b/i, "pickup"],
  [/\b(ambulance|police|fire)\b/i, "emergency"],
  [/\b(cars?)\b/i, "car"],
];
const COLOURS: [RegExp, string][] = [
  [/\b(red|laa?l|surkh)\b/i, "red"],
  [/\b(white|s[au]fai?d|sufed|safed)\b/i, "white"],
  [/\b(black|kaa?l[ia]|siyah)\b/i, "black"],
  [/\b(blue|nee?l[ia])\b/i, "blue"],
  [/\b(yellow|pee?l[ia])\b/i, "yellow"],
  [/\b(green|har[ia]|sabz)\b/i, "green"],
  [/\b(gr[ea]y|silver|surmai)\b/i, "grey"],
];

export function filtersIn(question: string): URLSearchParams {
  const query = new URLSearchParams();
  const plate = question.match(/\b([a-z]{1,4})[\s-]?(\d{2,4})\b/i);
  if (plate) query.set("plate", plate[1] + plate[2]);
  for (const [word, type] of TYPES) if (word.test(question)) query.append("vehicle_type", type);
  const colour = COLOURS.find(([word]) => word.test(question));
  if (colour) query.set("colour", colour[1]);
  return query;
}

/** A simple search by plate, type and colour, for when the model is not available. */
export async function plainSearch(question: string): Promise<Vehicle[]> {
  const query = filtersIn(question);
  if (query.size === 0) return [];
  query.set("limit", "8");
  return (await pipelineJson<VehicleList>(`/vehicles?${query}`)).vehicles;
}
