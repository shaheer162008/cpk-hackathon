import { afterEach, expect, test, vi } from "vitest";
import { makeToken, same, tokenIsValid } from "./signing";

const secret = "a".repeat(64);

afterEach(() => vi.useRealTimers());

test("a token works for its own purpose only", () => {
  const token = makeToken("session", 60, secret);
  expect(tokenIsValid("session", token, secret)).toBe(true);
  expect(tokenIsValid("live", token, secret)).toBe(false);
  expect(tokenIsValid("session", token, "b".repeat(64))).toBe(false);
});

test("a token cannot be extended or used after it expires", () => {
  vi.useFakeTimers();
  const token = makeToken("session", 60, secret);
  const [expiry, signature] = token.split(".");
  expect(tokenIsValid("session", `${Number(expiry) + 60}.${signature}`, secret)).toBe(false);
  vi.advanceTimersByTime(61_000);
  expect(tokenIsValid("session", token, secret)).toBe(false);
});

test("nonsense is refused", () => {
  for (const token of ["", ".", "abc", "1.2.3"]) {
    expect(tokenIsValid("session", token, secret)).toBe(false);
  }
  expect(same("a", "ab")).toBe(false);
});
