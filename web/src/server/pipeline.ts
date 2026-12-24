import "server-only";
import { env } from "./env";

/** A request to the pipeline, with the shared secret added. */
export function pipelineFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${env().APP_SECRET}`);
  return fetch(new URL(path, env().PIPELINE_URL), { ...init, headers, cache: "no-store" });
}

export async function pipelineJson<T>(path: string, init?: RequestInit): Promise<T> {
  const answer = await pipelineFetch(path, init);
  if (!answer.ok) throw new Error(`The pipeline answered with ${answer.status}`);
  return (await answer.json()) as T;
}
