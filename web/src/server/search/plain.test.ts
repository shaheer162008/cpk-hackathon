import { expect, test, vi } from "vitest";
vi.mock("server-only", () => ({}));
const { filtersIn } = await import("./plain");
const { toUtc, toLocal } = await import("./tools");
const { readAnswer } = await import("./agent");

test("the simple search understands loose Roman Urdu", () => {
  expect(filtersIn("laal gari dikhao").toString()).toBe("colour=red");
  expect(filtersIn("safaid car jo sham ko guzri").toString()).toBe("vehicle_type=car&colour=white");
  expect(filtersIn("T 3855 akhri bar kahan dekhi gayi").toString()).toBe("plate=T3855");
  expect(filtersIn("salam").size).toBe(0);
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
