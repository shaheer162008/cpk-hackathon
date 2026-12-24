import { z } from "zod";
import { ModelUnavailable } from "@/server/search/model";
import { draftReport, plainDraft } from "@/server/search/report";
import { isSignedIn } from "@/server/session";

const Given = z.object({ text: z.string().trim().min(3).max(1000) });

/** Turns the operator's own words into the fields of a report. It saves nothing. */
export async function POST(request: Request) {
  if (!(await isSignedIn())) return Response.json({ detail: "Not signed in" }, { status: 401 });
  const read = Given.safeParse(await request.json().catch(() => null));
  if (!read.success) {
    return Response.json({ detail: "Describe the vehicle in a few words" }, { status: 422 });
  }
  const { text } = read.data;
  try {
    const draft = await draftReport(text, request.signal);
    if (draft) return Response.json({ draft, problem: null });
    return Response.json({ draft: plainDraft(text), problem: "The AI gave no clear answer." });
  } catch (error) {
    if (request.signal.aborted) return new Response(null, { status: 499 });
    const problem =
      error instanceof ModelUnavailable ? error.message : "The AI could not be reached.";
    return Response.json({ draft: plainDraft(text), problem });
  }
}
