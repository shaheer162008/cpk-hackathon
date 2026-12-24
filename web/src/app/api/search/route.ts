import { z } from "zod";
import type { SearchEvent } from "@/lib/search";
import { env } from "@/server/env";
import { search } from "@/server/search/agent";
import { health, ModelUnavailable } from "@/server/search/model";
import { plainSearch } from "@/server/search/plain";
import { isSignedIn } from "@/server/session";

const Question = z.object({
  turns: z
    .array(z.object({ role: z.enum(["user", "assistant"]), text: z.string().min(1).max(4000) }))
    .min(1)
    .max(40),
  /** Minutes behind UTC, as Date.getTimezoneOffset gives it. */
  offset: z.number().int().min(-900).max(900),
});

/** The state for the sidebar's status dot. */
export async function GET() {
  if (!(await isSignedIn())) return Response.json({ detail: "Not signed in" }, { status: 401 });
  if (!env().OPEN_ROUTER) return Response.json({ state: "off", detail: "Add OPEN_ROUTER to .env" });
  return Response.json(
    health.state === "off"
      ? { state: "off", detail: "Ready. Starts with the first question" }
      : health,
  );
}

export async function POST(request: Request) {
  if (!(await isSignedIn())) return Response.json({ detail: "Not signed in" }, { status: 401 });
  const read = Question.safeParse(await request.json().catch(() => null));
  if (!read.success || read.data.turns.at(-1)?.role !== "user") {
    return Response.json({ detail: "The question is not valid" }, { status: 422 });
  }
  const { offset } = read.data;
  const turns = read.data.turns.slice(-8);
  const encoder = new TextEncoder();
  const stream = new ReadableStream({
    async start(controller) {
      const send = (event: SearchEvent) =>
        controller.enqueue(encoder.encode(`${JSON.stringify(event)}\n`));
      try {
        for await (const event of search(turns, offset, request.signal)) send(event);
      } catch (error) {
        if (request.signal.aborted) return;
        const known = error instanceof ModelUnavailable;
        if (!known) console.error("search failed", error instanceof Error ? error.message : "");
        const reason = known ? error.message : "The AI search failed.";
        const asked = turns.filter((turn) => turn.role === "user").map((turn) => turn.text);
        const plain = await plainSearch(asked, offset).catch(() => ({
          text: "The records could not be searched.",
          vehicles: [],
        }));
        send({ kind: "error", text: `${plain.text}\n${reason}`, vehicles: plain.vehicles });
      } finally {
        if (!request.signal.aborted) controller.close();
      }
    },
  });
  return new Response(stream, {
    headers: { "Content-Type": "application/x-ndjson", "Cache-Control": "no-store" },
  });
}
