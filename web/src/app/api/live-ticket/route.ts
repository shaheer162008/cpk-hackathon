import { env } from "@/server/env";
import { isSignedIn } from "@/server/session";
import { makeToken } from "@/server/signing";

/** Where and how the browser can open the live connection. The ticket works for one minute. */
export async function GET() {
  if (!(await isSignedIn())) return Response.json({ detail: "Not signed in" }, { status: 401 });
  const { APP_SECRET, PIPELINE_URL } = env();
  const url = new URL("/ws", PIPELINE_URL);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  url.searchParams.set("ticket", makeToken("live", 60, APP_SECRET));
  return Response.json({ url: url.toString() }, { headers: { "Cache-Control": "no-store" } });
}
