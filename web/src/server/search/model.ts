import "server-only";
import { env } from "../env";
import type { ServiceState } from "@/lib/types";

const URL = "https://openrouter.ai/api/v1/chat/completions";

export type Part =
  { type: "text"; text: string } | { type: "image_url"; image_url: { url: string } };
export type Call = { id: string; type?: "function"; function: { name: string; arguments: string } };
export type Message =
  | { role: "system" | "user"; content: string | Part[] }
  | { role: "assistant"; content: string | null; tool_calls?: Call[] }
  | { role: "tool"; tool_call_id: string; content: string };

/** What the last request showed. The sidebar's status dot reads it. */
export const health: { state: ServiceState; detail: string | null } = {
  state: "off",
  detail: null,
};

export class ModelUnavailable extends Error {
  constructor(detail: string) {
    super(detail);
    Object.assign(health, { state: "error", detail });
  }
}

/** One request to the search model on OpenRouter. */
export async function chat(
  messages: Message[],
  signal: AbortSignal,
  options: { tools?: unknown; tool_choice?: "auto" | "none" | "required"; timeout?: number } = {},
): Promise<{ content: string | null; tool_calls?: Call[] }> {
  const { OPEN_ROUTER, SEARCH_MODEL } = env();
  if (!OPEN_ROUTER) throw new ModelUnavailable("Add OPEN_ROUTER to .env to use the AI.");
  const { timeout = 60_000, ...rest } = options;
  let answer: Response;
  try {
    answer = await fetch(URL, {
      method: "POST",
      headers: { Authorization: `Bearer ${OPEN_ROUTER}`, "Content-Type": "application/json" },
      body: JSON.stringify({
        model: SEARCH_MODEL,
        messages,
        ...rest,
        temperature: 0.2,
        max_tokens: 1500,
        reasoning: { enabled: false },
      }),
      signal: AbortSignal.any([signal, AbortSignal.timeout(timeout)]),
    });
  } catch (error) {
    if (signal.aborted) throw error;
    throw new ModelUnavailable("The AI model did not answer in time.");
  }
  const said = (await answer.json().catch(() => null)) as {
    choices?: { message: { content: string | null; tool_calls?: Call[] } }[];
    error?: { code?: number };
  } | null;
  const code = answer.ok ? said?.error?.code : answer.status;
  const message = said?.choices?.[0]?.message;
  if (code || !message) {
    const reasons: Record<number, string> = {
      401: "The OpenRouter key was refused. Check OPEN_ROUTER in .env.",
      402: "The OpenRouter account has a negative balance.",
      404: "OpenRouter does not have this model. Check SEARCH_MODEL in .env.",
      429: "The free limit of the AI model is reached. Try again in a minute, or tomorrow.",
    };
    throw new ModelUnavailable(reasons[code ?? 0] ?? "The AI model is busy.");
  }
  Object.assign(health, { state: "running", detail: null });
  return message;
}
