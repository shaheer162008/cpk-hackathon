import "server-only";
import type { Vehicle, VehicleList } from "@/lib/types";
import { pipelineJson } from "../pipeline";
import { GARI_TYPES, colourIn, namesVehicles, plateIn, saysGari, typesIn } from "./words";

/** Finds the filters without a model. "Gari" means cars, unless a plate or the wrong way is asked. */
export function filtersIn(question: string): URLSearchParams {
  const query = new URLSearchParams();
  const plate = plateIn(question);
  if (plate) query.set("plate", plate);
  const wrongWay = /\b(ulti|ulta|gh?ala+t|wrong)\s?(side|taraf|way|direction)?\b/i.test(question);
  if (wrongWay) query.set("wrong_way", "true");
  const gari = saysGari(question) && !plate && !wrongWay;
  for (const type of gari ? GARI_TYPES : typesIn(question)) query.append("vehicle_type", type);
  const colour = colourIn(question);
  if (colour) query.set("colour", colour);
  return query;
}

/** A simple search by plate, type and colour, for when the model is not available. */
export async function plainSearch(question: string): Promise<Vehicle[]> {
  const query = filtersIn(question);
  if (query.size === 0 && !namesVehicles(question)) return [];
  query.set("limit", "8");
  return (await pipelineJson<VehicleList>(`/vehicles?${query}`)).vehicles;
}
