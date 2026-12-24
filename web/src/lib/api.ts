import useSWR, { type SWRConfiguration } from "swr";

/** A failed request, with words that can be shown to the operator. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

export async function api<T>(path: string, init: { method?: string; body?: unknown } = {}) {
  const isForm = init.body instanceof FormData;
  const answer = await fetch(`/api/pipeline/${path}`, {
    method: init.method ?? (init.body === undefined ? "GET" : "POST"),
    headers: init.body === undefined || isForm ? undefined : { "Content-Type": "application/json" },
    body:
      init.body === undefined
        ? undefined
        : isForm
          ? (init.body as FormData)
          : JSON.stringify(init.body),
  });
  if (answer.status === 401) window.location.replace("/login");
  if (!answer.ok) {
    const said: unknown = await answer.json().catch(() => null);
    const detail =
      said && typeof said === "object" && "detail" in said && typeof said.detail === "string"
        ? said.detail
        : "Something in this form is not valid";
    throw new ApiError(detail, answer.status);
  }
  return (answer.status === 204 ? undefined : await answer.json()) as T;
}

/** Reads from the pipeline and keeps the last answer on screen while a new one loads. */
export function useApi<T>(path: string | null, options?: SWRConfiguration<T, Error>) {
  return useSWR<T, Error>(path, (p: string) => api<T>(p), {
    keepPreviousData: true,
    revalidateOnFocus: false,
    ...options,
  });
}

export function message(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong";
}
