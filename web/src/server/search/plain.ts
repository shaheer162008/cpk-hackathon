import "server-only";
import type { Vehicle } from "@/lib/types";
import { Toolbox, toLocal } from "./tools";
import {
  colourIn,
  makeIn,
  meansGari,
  modelIn,
  namesVehicles,
  plateIn,
  plateStatusIn,
  saysWrongWay,
  typesIn,
} from "./words";

/** The same names as the filters of the find_vehicles tool. */
export type Filters = {
  plate?: string;
  vehicle_type?: string[];
  colour?: string;
  make?: string;
  model?: string;
  plate_status?: string;
  wrong_way?: boolean;
  since?: string;
  until?: string;
};

/** Hours of the day, as people in Pakistan name them. The night ends the next morning. */
const PARTS: [RegExp, number, number][] = [
  [/\b(suba+h?|morning|fajr)\b/i, 5, 12],
  [/\b(do?pa?ha?r|noon|afternoon)\b/i, 12, 16],
  [/\b(sha+m|evening)\b/i, 16, 20],
  [/\b(ra+t|night|tonight)\b/i, 20, 29],
];

const hours = (day: string, hour: number) =>
  new Date(Date.parse(`${day}T00:00Z`) + hour * 3_600_000).toISOString().slice(0, 16);

/** The local time a question speaks of: "kal", "aaj subah", "raat ko". */
export function timeIn(question: string, local: string): Pick<Filters, "since" | "until"> {
  const yesterday = /\b(kal|yesterday)\b/i.test(question);
  const part = PARTS.find(([word]) => word.test(question));
  if (!yesterday && !part && !/\b(aa?j|today)\b/i.test(question)) return {};
  const night = part?.[1] === 20;
  // At 1 am "raat" is the night that is still going on, so it began the day before.
  const back = yesterday || (night && Number(local.slice(11, 13)) < 5) ? 24 : 0;
  const day = hours(local.slice(0, 10), -back).slice(0, 10);
  return { since: hours(day, part?.[1] ?? 0), until: hours(day, part?.[2] ?? 24) };
}

/** What a question asks for, read without a model. `local` is the local time now. */
export function filtersIn(question: string, local = toLocal(new Date().toISOString(), 0)): Filters {
  const types = typesIn(question);
  const plate = plateIn(question);
  const colour = colourIn(question);
  const make = makeIn(question);
  const model = modelIn(question);
  const status = plate ? null : plateStatusIn(question);
  return {
    ...(plate && { plate }),
    ...(types.length > 0 && { vehicle_type: types }),
    ...(colour && { colour }),
    ...(make && { make }),
    ...(model && { model }),
    ...(status && { plate_status: status }),
    ...(saysWrongWay(question) && { wrong_way: true }),
    ...timeIn(question, local),
  };
}

/**
 * The filters when simple words say all of the question, or null. The records are then read before
 * the model is asked, which saves one of its few requests and leaves it nothing to make up.
 */
export function certainFilters(question: string, local: string): Filters | null {
  // Reports, places, hours and what only a picture shows are for the model to work out.
  if (/\d\s?(baj|:|am\b|pm\b)|chor|stolen|report|sticker|likh|damage|toot|dent/i.test(question)) {
    return null;
  }
  const filters = filtersIn(question, local);
  const { plate, vehicle_type, colour, make, model, plate_status, wrong_way } = filters;
  return plate || vehicle_type || colour || make || model || plate_status || wrong_way
    ? filters
    : null;
}

/** A search by the words alone, for when the model is not available. */
export async function plainSearch(
  questions: string[],
  offset: number,
): Promise<{ text: string; vehicles: Vehicle[] }> {
  const question = questions.at(-1) ?? "";
  const filters = filtersIn(question, toLocal(new Date().toISOString(), offset));
  if (Object.keys(filters).length === 0 && !namesVehicles(question)) {
    return { text: "Ask with a plate, a type, a colour or a day.", vehicles: [] };
  }
  const tools = new Toolbox(offset, meansGari(questions));
  const { found = [], total = 0 } = await tools.use("find_vehicles", JSON.stringify(filters));
  const more = total > found.length ? ` The ${found.length} newest are shown.` : "";
  const count = total === 1 ? "1 vehicle" : `${total || "No"} vehicles`;
  return { text: `${count} found.${more}`, vehicles: found };
}
