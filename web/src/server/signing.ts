import { createHmac, timingSafeEqual } from "node:crypto";

export function sign(text: string, secret: string): string {
  return createHmac("sha256", secret).update(text).digest("hex");
}

export function same(a: string, b: string): boolean {
  // Compare hashes, so that the time taken says nothing about the length either.
  const [x, y] = [a, b].map((v) => createHmac("sha256", "same").update(v).digest());
  return timingSafeEqual(x, y);
}

/** "<expiry>.<signature>". The purpose keeps one kind of token from being used as another. */
export function makeToken(purpose: string, seconds: number, secret: string): string {
  const expiry = Math.floor(Date.now() / 1000) + seconds;
  return `${expiry}.${sign(`${purpose}:${expiry}`, secret)}`;
}

export function tokenIsValid(purpose: string, token: string, secret: string): boolean {
  const [expiry, signature = "", extra] = token.split(".");
  if (extra !== undefined || !/^\d+$/.test(expiry)) return false;
  if (Number(expiry) * 1000 < Date.now()) return false;
  return same(signature, sign(`${purpose}:${expiry}`, secret));
}
