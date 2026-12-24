import { expect, test, vi } from "vitest";
import { plainDraft, readDraft } from "./report";

vi.mock("server-only", () => ({}));

test("reads the fields, also with words around the JSON", () => {
  const answer =
    'Here: {"plate":"t 3855","vehicle_type":"car","make":"Suzuki","model":"Mehran","colour":"red","note":null}';
  expect(readDraft(answer, "laal mehran T-3855 chori hogayi")).toEqual({
    plate: "T3855",
    vehicle_type: "car",
    make: "Suzuki",
    model: "Mehran",
    colour: "red",
    note: null,
  });
});

test("a plate that nobody said is dropped", () => {
  expect(
    readDraft('{"plate":"ABC123","colour":"red"}', "laal gari chori hogayi")?.plate,
  ).toBeNull();
});

test("an unknown type is left open and nonsense is refused", () => {
  expect(readDraft('{"vehicle_type":"spaceship"}', "x")?.vehicle_type).toBeNull();
  expect(readDraft("I cannot do that", "x")).toBeNull();
});

test("without the model simple rules still fill what they can", () => {
  const draft = plainDraft("safed bike KKL 5084 chori hogayi saddar se");
  expect(draft).toMatchObject({ plate: "KKL5084", vehicle_type: "two_wheeler", colour: "white" });
  expect(draft.note).toContain("saddar");
});
