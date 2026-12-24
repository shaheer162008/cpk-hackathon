"use server";

import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { playOnce } from "@/server/play-once";
import { closeSession, loginIsCorrect, openSession } from "@/server/session";

export type LoginState = { error?: string; email?: string };

const LIMIT = 8;
const WINDOW_MS = 5 * 60 * 1000;
const failures = new Map<string, { count: number; until: number }>();

export async function login(_: LoginState, form: FormData): Promise<LoginState> {
  const email = String(form.get("email") ?? "");
  const password = String(form.get("password") ?? "");
  const from = (await headers()).get("x-forwarded-for") ?? "local";
  const before = failures.get(from);
  if (before && before.until > Date.now() && before.count >= LIMIT) {
    return { email, error: "Too many attempts. Wait five minutes and try again." };
  }
  if (!loginIsCorrect(email, password)) {
    const count = before && before.until > Date.now() ? before.count + 1 : 1;
    failures.set(from, { count, until: Date.now() + WINDOW_MS });
    return { email, error: "The email or password is wrong." };
  }
  failures.delete(from);
  await openSession();
  // The live picture is on this page, so whoever logs in sees the video from its start.
  redirect((await playOnce()) ? "/live" : "/");
}

export async function logout(): Promise<void> {
  await closeSession();
  redirect("/login");
}
