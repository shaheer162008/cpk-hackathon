import "server-only";
import { cookies } from "next/headers";
import { env } from "./env";
import { makeToken, same, tokenIsValid } from "./signing";

export const SESSION_COOKIE = "vehicle-watch-session";
const DAY = 24 * 60 * 60;

export function loginIsCorrect(email: string, password: string): boolean {
  const { EMAIL, PASSWORD } = env();
  const goodEmail = same(email.trim().toLowerCase(), EMAIL.trim().toLowerCase());
  const goodPassword = same(password, PASSWORD);
  return goodEmail && goodPassword;
}

export async function openSession(): Promise<void> {
  const jar = await cookies();
  jar.set(SESSION_COOKIE, makeToken("session", DAY, env().APP_SECRET), {
    httpOnly: true,
    sameSite: "strict",
    // The demo runs on http://localhost. Browsers treat that as secure, but not a LAN address.
    secure: false,
    path: "/",
    maxAge: DAY,
  });
}

export async function closeSession(): Promise<void> {
  (await cookies()).delete(SESSION_COOKIE);
}

export async function isSignedIn(): Promise<boolean> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  return token !== undefined && tokenIsValid("session", token, env().APP_SECRET);
}
