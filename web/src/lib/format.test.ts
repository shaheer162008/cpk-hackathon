import { expect, test } from "vitest";
import { duration, percent, plateText } from "./format";

test("plates are spaced like real ones", () => {
  expect(plateText("T3855")).toBe("T 3855");
  expect(plateText("BVP596")).toBe("BVP 596");
  expect(plateText("ABC")).toBe("ABC");
  expect(plateText("AB12CD")).toBe("AB 12 CD");
});

test("percent and duration", () => {
  expect(percent(0.956)).toBe("96%");
  expect(percent(null)).toBe("");
  expect(duration(420.4)).toBe("420 ms");
  expect(duration(1240)).toBe("1.2 s");
});
