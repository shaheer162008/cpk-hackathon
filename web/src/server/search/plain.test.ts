import { expect, test, vi } from "vitest";
vi.mock("server-only", () => ({}));
const pipelineJson = vi.fn();
vi.mock("../pipeline", () => ({ pipelineJson, pipelineFetch: vi.fn() }));
const { filtersIn } = await import("./plain");
const { Toolbox, mend, toUtc, toLocal } = await import("./tools");
const { meansGari } = await import("./words");
const { readAnswer } = await import("./agent");

const CARS = ["car", "van", "pickup", "htv", "emergency"];
const types = (question: string) => filtersIn(question).getAll("vehicle_type");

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
  expect(filtersIn("KCM 4786 wali gari").toString()).toBe("plate=KCM4786");
  expect(filtersIn("ulti side wali gari").toString()).toBe("wrong_way=true");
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
    van: ["van", "hiace", "hiroof", "high roof", "wagon", "bolan"],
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
      expect(filtersIn(`${word} gari dikhao`).get("colour"), word).toBe(colour);
    }
  }
  expect(filtersIn("har gari dikhao").get("colour")).toBeNull();
  expect(filtersIn("kal ki gari").get("colour")).toBeNull();
});

test("only a real plate is taken for a plate", () => {
  expect(filtersIn("T 3855 akhri bar kahan dekhi gayi").toString()).toBe("plate=T3855");
  expect(filtersIn("bmn-694").toString()).toBe("plate=bmn694");
  for (const question of ["kal 10 baje", "laal 125", "CG 125", "gari 3855 wali", "aaj 11:30"]) {
    expect(filtersIn(question).get("plate"), question).toBeNull();
  }
  expect(filtersIn("salam").size).toBe(0);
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
