"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import type { SearchEvent } from "@/lib/search";
import type { Vehicle } from "@/lib/types";

export type Turn = {
  id: number;
  question: string;
  steps: string[];
  answer?: string;
  /** The model could not answer. The vehicles then come from a simple search. */
  failed?: boolean;
  vehicles: Vehicle[];
};

const UNFINISHED = "The search did not finish. Try again.";

async function* read(body: ReadableStream<Uint8Array>): AsyncGenerator<SearchEvent> {
  const reader = body
    .pipeThrough(new TextDecoderStream() as ReadableWritablePair<string, Uint8Array>)
    .getReader();
  let rest = "";
  for (;;) {
    const { done, value } = await reader.read();
    rest += value ?? "";
    const lines = rest.split("\n");
    rest = lines.pop() ?? "";
    for (const line of lines) yield JSON.parse(line) as SearchEvent;
    if (done) return;
  }
}

type Search = {
  turns: Turn[];
  busy: boolean;
  ask: (question: string) => Promise<void>;
  stop: () => void;
  clear: () => void;
};

const SearchContext = createContext<Search | null>(null);

/** One conversation for the whole app, so it goes on while the operator looks at another page. */
export function SearchProvider({ children }: { children: ReactNode }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const kept = useRef<Turn[]>([]);
  const running = useRef<AbortController | null>(null);

  const save = useCallback((next: Turn[]) => {
    kept.current = next;
    setTurns(next);
  }, []);

  const ask = useCallback(
    async (question: string) => {
      if (running.current) return;
      const id = Date.now();
      const change = (part: (turn: Turn) => Partial<Turn>) =>
        save(kept.current.map((turn) => (turn.id === id ? { ...turn, ...part(turn) } : turn)));
      const said = kept.current.flatMap((turn) => [
        { role: "user", text: turn.question },
        ...(turn.answer && !turn.failed ? [{ role: "assistant", text: turn.answer }] : []),
      ]);
      const control = new AbortController();
      running.current = control;
      save([...kept.current, { id, question, steps: [], vehicles: [] }]);
      setBusy(true);
      try {
        const answer = await fetch("/api/search", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            turns: [...said.slice(-7), { role: "user", text: question }],
            offset: new Date().getTimezoneOffset(),
          }),
          signal: control.signal,
        });
        if (answer.status === 401) return window.location.replace("/login");
        if (!answer.ok || !answer.body) throw new Error();
        for await (const event of read(answer.body)) {
          if (event.kind === "step") change((turn) => ({ steps: [...turn.steps, event.text] }));
          else {
            change(() => ({
              answer: event.text || "No answer came back. Ask again in other words.",
              vehicles: event.vehicles,
              failed: event.kind === "error",
            }));
          }
        }
        change((turn) => (turn.answer === undefined ? { failed: true, answer: UNFINISHED } : {}));
      } catch {
        change(() => ({
          failed: true,
          answer: control.signal.aborted ? "Stopped." : UNFINISHED,
        }));
      } finally {
        running.current = null;
        setBusy(false);
      }
    },
    [save],
  );
  useEffect(() => {
    function key(event: KeyboardEvent) {
      if (event.key.toLowerCase() !== "k" || !(event.ctrlKey || event.metaKey)) return;
      event.preventDefault();
      document.querySelector<HTMLTextAreaElement>("textarea[data-ask]")?.focus();
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  const stop = useCallback(() => running.current?.abort(), []);
  const clear = useCallback(() => save([]), [save]);

  const value = useMemo(() => ({ turns, busy, ask, stop, clear }), [turns, busy, ask, stop, clear]);
  return <SearchContext value={value}>{children}</SearchContext>;
}

export function useSearch(): Search {
  const search = useContext(SearchContext);
  if (!search) throw new Error("useSearch needs a SearchProvider");
  return search;
}
