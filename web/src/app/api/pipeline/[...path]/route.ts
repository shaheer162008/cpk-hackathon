import type { NextRequest } from "next/server";
import { pipelineFetch } from "@/server/pipeline";
import { isSignedIn } from "@/server/session";

const PASSED_ON = ["content-type", "content-length", "cache-control"];

async function forward(
  request: NextRequest,
  { params }: RouteContext<"/api/pipeline/[...path]">,
): Promise<Response> {
  if (!(await isSignedIn())) {
    return Response.json({ detail: "Please sign in again" }, { status: 401 });
  }
  const path = (await params).path.map(encodeURIComponent).join("/");
  const hasBody = request.body !== null && request.method !== "GET";
  const type = request.headers.get("content-type");
  try {
    const answer = await pipelineFetch(`/${path}${request.nextUrl.search}`, {
      method: request.method,
      headers: type ? { "Content-Type": type } : undefined,
      body: hasBody ? request.body : undefined,
      signal: request.signal,
      // Uploads and the live picture are streamed, never held in memory.
      ...(hasBody ? { duplex: "half" } : {}),
    } as RequestInit);
    const headers = new Headers();
    for (const name of PASSED_ON) {
      const value = answer.headers.get(name);
      if (value) headers.set(name, value);
    }
    return new Response(answer.body, { status: answer.status, headers });
  } catch {
    return Response.json(
      { detail: "The pipeline service is not running. Start it with: npm start" },
      { status: 503 },
    );
  }
}

export { forward as GET, forward as POST, forward as PUT, forward as PATCH, forward as DELETE };
