import { expect, test, vi } from "vitest";
vi.mock("server-only", () => ({}));
const pipelineJson = vi.fn();
vi.mock("../pipeline", () => ({ pipelineJson, pipelineFetch: vi.fn() }));
const { certainFilters, filtersIn, plainSearch, timeIn } = await import("./plain");
const { Toolbox, mend, toUtc, toLocal } = await import("./tools");
const { meansGari, saysGari } = await import("./words");
const { readAnswer } = await import("./agent");

const CARS = ["car", "van", "pickup", "htv", "emergency"];
const types = (question: string) =>
  saysGari(question) ? CARS : (filtersIn(question).vehicle_type ?? []);

test("gari means a car, not a motorcycle or a rickshaw", () => {
  for (const word of [
    "gari",
    "gaari",
    "gaadi",
    "gadi",
    "garri",
    "gariyan",
    "gaariyan",
    "gariyon",
  ]) {
    expect(types(`laal ${word} dikhao`), word).toEqual(CARS);
  }
  expect(types("bus laal gari dikhao")).toEqual(CARS);
  expect(types("sari laal gariyan")).toEqual(CARS);
  // All vehicles, a plate and the wrong way are about every type.
  expect(types("sab gariyan dikhao")).toEqual([]);
  expect(filtersIn("KCM 4786 wali gari")).toEqual({ plate: "KCM4786" });
  expect(filtersIn("ulti side wali gari")).toEqual({ wrong_way: true });
});

test("a named type wins over gari", () => {
  const named: Record<string, string[]> = {
    two_wheeler: [
      "bike",
      "bikes",
      "byke",
      "motorcycle",
      "motor saikal",
      "scooty",
      "honda 125",
      "CD 70",
    ],
    three_wheeler: [
      "rickshaw",
      "riksha",
      "rikshaw",
      "raksha",
      "rikshay",
      "chingchi",
      "chinqchi",
      "qingqi",
    ],
    van: ["van", "hiace", "hiroof", "high roof", "wagon"],
    htv: ["truck", "bus", "tanker"],
    pickup: ["pickup", "pick up", "shehzore"],
    emergency: ["ambulance", "police"],
    car: ["car", "cars", "jeep"],
  };
  for (const [type, words] of Object.entries(named)) {
    for (const word of words) expect(types(`laal ${word} dikhao`), word).toEqual([type]);
  }
  expect(types("laal wali kahan rakha hai, mujhe chahiye")).toEqual([]);
  expect(types("police ki gari")).toEqual(["emergency"]);
});

test("everyday colour words become one English word", () => {
  const colours: Record<string, string[]> = {
    red: ["laal", "lal", "surkh", "red"],
    white: ["safaid", "safed", "sufaid", "sufed", "safeed", "sfaid", "white"],
    black: ["kaali", "kali", "kala", "kaala", "kaly", "black"],
    blue: ["neeli", "nili", "neela", "blue"],
    yellow: ["peeli", "pili", "peela", "yellow"],
    green: ["hari", "hara", "sabz", "green"],
    grey: ["surmai", "silver", "grey", "gray"],
    brown: ["bhoori", "bhura", "brown"],
  };
  for (const [colour, words] of Object.entries(colours)) {
    for (const word of words) {
      expect(filtersIn(`${word} gari dikhao`).colour, word).toBe(colour);
    }
  }
  expect(filtersIn("har gari dikhao").colour).toBeUndefined();
  expect(filtersIn("kal ki gari").colour).toBeUndefined();
});

test("only a real plate is taken for a plate", () => {
  expect(filtersIn("T 3855 akhri bar kahan dekhi gayi")).toEqual({ plate: "T3855" });
  expect(filtersIn("bmn-694")).toEqual({ plate: "bmn694" });
  for (const question of ["kal 10 baje", "laal 125", "CG 125", "gari 3855 wali", "aaj 11:30"]) {
    expect(filtersIn(question).plate, question).toBeUndefined();
  }
  expect(filtersIn("salam")).toEqual({});
  expect(filtersIn("sticker wali van dikhao")).toEqual({
    vehicle_type: ["van"],
    shows: "decoration",
  });
  expect(filtersIn("tooti hui gariyan")).toEqual({ shows: "damage" });
});

test("a short next question keeps its subject", () => {
  expect(meansGari(["laal gari dikhao", "aur safed?"])).toBe(true);
  expect(meansGari(["laal gari dikhao", "aur bikes?"])).toBe(false);
  expect(meansGari(["laal gari dikhao", "sab vehicles"])).toBe(false);
  expect(meansGari(["laal bike", "aur gari?"])).toBe(true);
  expect(meansGari(["salam"])).toBe(false);
});

test("the agent's search never returns a motorcycle for gari", async () => {
  const asked: string[] = [];
  pipelineJson.mockImplementation((path: string) => {
    asked.push(path);
    return Promise.resolve({ vehicles: [], total: 0 });
  });
  const search = (gari: boolean, input: object) =>
    new Toolbox(-300, gari).use("find_vehicles", JSON.stringify(input));
  await search(true, { colour: "laal", vehicle_type: ["car", "two_wheeler"] });
  expect(asked.length).toBeGreaterThan(0);
  for (const path of asked) expect(path).not.toContain("two_wheeler");
  expect(asked[0]).toContain("colour=red");
  asked.length = 0;
  await search(true, { plate: "KCM4786" });
  await search(false, { vehicle_type: ["two_wheeler"] });
  expect(asked[0]).not.toContain("vehicle_type");
  expect(asked[1]).toContain("vehicle_type=two_wheeler");
});

test("a car with the details of the motorcycle before it is left out", async () => {
  const vehicle = (id: string, model: string) => ({
    event_id: id,
    vehicle_type: "car",
    type_confidence: 0.7,
    plate: { text: null, status: "unclear" },
    camera_name: "Main Road",
    last_seen_at: "2026-01-31T12:00:00Z",
    notes: [],
    details: { status: "done", colour: "black", make: "x", model, damage: [], decoration: [] },
  });
  pipelineJson.mockResolvedValue({
    vehicles: [vehicle("aaaaaa1", "CG 125"), vehicle("bbbbbb2", "Mira")],
    total: 2,
  });
  const answer = await plainSearch(["kaali gari dikhao"], -300);
  expect(answer.vehicles.map((v) => v.details.model)).toEqual(["Mira"]);
  expect(answer.text).toBe("1 vehicle mili hai.");
});

test("days and parts of the day are understood in local time", () => {
  const evening = "2026-01-31T23:10:00";
  expect(timeIn("aaj kitni bikes guzri", evening)).toEqual({
    since: "2026-01-31T00:00",
    until: "2026-02-01T00:00",
  });
  expect(timeIn("kal sham ko", evening)).toEqual({
    since: "2026-01-30T16:00",
    until: "2026-01-30T20:00",
  });
  // After midnight "raat" is still the same night.
  expect(timeIn("raat ko laal gari", "2026-02-01T01:00:00")).toEqual({
    since: "2026-01-31T20:00",
    until: "2026-02-01T05:00",
  });
  expect(timeIn("laal gari", evening)).toEqual({});
});

test("makes, models and plates that are clear are understood", () => {
  expect(filtersIn("laal mehran")).toEqual({ colour: "red", model: "Mehran" });
  expect(filtersIn("Show white cars with a clear plate")).toEqual({
    vehicle_type: ["car"],
    colour: "white",
    plate_status: "read",
  });
  expect(filtersIn("bina plate wali bike")).toEqual({
    vehicle_type: ["two_wheeler"],
    plate_status: "missing",
  });
});

test("only a question that simple words cover is searched before the model", () => {
  const now = "2026-01-31T12:00:00";
  expect(certainFilters("laal gari dikhao", now)).toEqual({ colour: "red" });
  for (const question of [
    "salam",
    "chori ki laal gari",
    "5 baje ke baad laal gari",
    "sab gariyan",
  ]) {
    expect(certainFilters(question, now), question).toBeNull();
  }
});

test("loose arguments of the model are mended", () => {
  expect(mend({ vehicle_type: "car", limit: "20", colour: "", wrong_way: "false" })).toEqual({
    vehicle_type: ["car"],
    limit: 12,
    wrong_way: false,
  });
  expect(mend({ vehicle_type: '["car", "van"]', limit: 0 })).toEqual({
    vehicle_type: ["car", "van"],
  });
});

test("the agent's local times become UTC", () => {
  expect(toUtc("2026-01-31T17:00", -300)).toBe("2026-01-31T12:00:00.000Z");
  expect(toUtc("2026-01-31", -300)).toBe("2026-01-30T19:00:00.000Z");
  expect(toUtc("nonsense", 0)).toBeNull();
  expect(toLocal("2026-01-31T12:00:00Z", -300)).toBe("2026-01-31T17:00:00");
});

test("the line with ids is taken off the answer", () => {
  expect(readAnswer("Ek laal car mili.\nSHOW: 1a2b3c, ffffff")).toEqual({
    text: "Ek laal car mili.",
    ids: ["1a2b3c", "ffffff"],
  });
  expect(readAnswer("Kuch nahi mila.").ids).toEqual([]);
});
