import { expect, test } from "vitest";
import { Facts, isUrdu } from "./check";

function facts(): Facts {
  const known = new Facts();
  known.allow("Show white cars with a clear plate 2026-01-31T19:20:00");
  known.count(2);
  known.learn({
    total: 2,
    vehicles: [
      { id: "ab1234", plate: "BVP596", type_confidence: 0.93, seen: "31 January, 7:15 am" },
      { id: "cd5678", plate: "CBB313", seen: "31 January, 7:16 am", details: { model: "CG 125" } },
    ],
  });
  return known;
}

test("a plate or a count that is in no record is found", () => {
  const known = facts();
  expect(known.unknown("2 white cars: BVP596 at 7:15 am and CBB 313, 93% sure.")).toEqual([]);
  expect(known.unknown("Two white cars were seen on 31 January. One is a CG 125.")).toEqual([]);
  expect(known.unknown("BVP596 aur doosri white car plate ABC123")).toEqual(["ABC123"]);
  expect(known.unknown("7 white cars were found")).toContain("7 white cars");
  expect(known.unknown("Paanch gariyan mili hain")).toContain("5 gariyan");
  expect(known.unknown("Seen at 9:45 pm")).toEqual(["9", "45"]);
  expect(known.unknown("The id is ab1234")).not.toEqual([]);
});

test("the answer keeps the language of the question", () => {
  expect(isUrdu(["Show white cars with a clear plate"])).toBe(false);
  expect(isUrdu(["Which vehicles went the wrong way today?"])).toBe(false);
  expect(isUrdu(["laal gari dikhao"])).toBe(true);
  expect(isUrdu(["laal gari dikhao", "T 3855"])).toBe(true);
  expect(isUrdu(["laal gari dikhao", "Show the red car again"])).toBe(false);
});
