"use client";

import { useState, type KeyboardEvent, type SubmitEvent } from "react";
import { ArrowUpIcon, SquareIcon } from "lucide-react";
import { Confidence, Plate } from "@/components/plate";
import { VehiclePicture } from "@/components/vehicle-picture";
import { Button } from "@/components/ui/button";
import {
  MessageScroller,
  MessageScrollerButton,
  MessageScrollerContent,
  MessageScrollerItem,
  MessageScrollerProvider,
  MessageScrollerViewport,
} from "@/components/ui/message-scroller";
import { Spinner } from "@/components/ui/spinner";
import { VehicleSheet } from "@/features/detections/vehicle-sheet";
import { useSearch, type Turn } from "@/features/search/search-provider";
import { TYPE_NAMES, dayAndTime } from "@/lib/format";
import type { Vehicle } from "@/lib/types";
import { cn } from "@/lib/utils";

const EXAMPLES = [
  "Laal gari dikhao",
  "T 3855 akhri bar kahan dekhi gayi?",
  "Show white cars with a clear plate",
  "Aaj kitni bikes guzri?",
];

/** Questions to start with, for somebody who has not asked anything yet. */
export function Examples({ className }: { className?: string }) {
  const { ask } = useSearch();
  return (
    <div className={cn("flex flex-wrap gap-2", className)}>
      {EXAMPLES.map((example) => (
        <Button key={example} variant="outline" onClick={() => ask(example)}>
          {example}
        </Button>
      ))}
    </div>
  );
}

/** The questions and answers so far. It fits any width: the page, the dashboard and the chat box. */
export function Conversation() {
  const { turns } = useSearch();
  const [open, setOpen] = useState<Vehicle | null>(null);
  return (
    <div className="@container flex min-h-0 flex-1 flex-col">
      <MessageScrollerProvider autoScroll>
        <MessageScroller className="flex-1">
          <MessageScrollerViewport>
            <MessageScrollerContent className="mx-auto w-full max-w-3xl gap-8 px-4 py-5 @2xl:gap-10 @2xl:px-8">
              {turns.map((turn) => (
                <MessageScrollerItem key={turn.id} messageId={String(turn.id)} scrollAnchor>
                  <Exchange turn={turn} onOpen={setOpen} />
                </MessageScrollerItem>
              ))}
            </MessageScrollerContent>
          </MessageScrollerViewport>
          <MessageScrollerButton />
        </MessageScroller>
      </MessageScrollerProvider>
      <VehicleSheet vehicle={open} onClose={() => setOpen(null)} />
    </div>
  );
}

function Exchange({ turn, onOpen }: { turn: Turn; onOpen: (vehicle: Vehicle) => void }) {
  const waiting = turn.answer === undefined;
  return (
    <div className="flex flex-col gap-4 @2xl:gap-5">
      <p className="max-w-[80%] self-end rounded-2xl bg-muted px-4 py-2.5 text-sm wrap-break-word @2xl:text-base whitespace-pre-wrap">
        {turn.question}
      </p>
      <div className="flex flex-col gap-4" aria-live="polite">
        {(waiting || turn.steps.length > 0) && (
          <ul className="flex flex-col gap-1 text-sm text-muted-foreground">
            {turn.steps.map((step, i) => (
              <li key={i} className="animate-arrive">
                {step}
              </li>
            ))}
            {waiting && (
              <li className="flex items-center gap-2">
                <Spinner />
                Thinking
              </li>
            )}
          </ul>
        )}
        {turn.answer && (
          <p className="animate-arrive text-sm leading-relaxed whitespace-pre-wrap @2xl:text-base">
            {turn.answer}
          </p>
        )}
        {turn.failed && turn.vehicles.length > 0 && (
          <p className="text-sm text-muted-foreground">
            These come from a simple search by plate, type and colour.
          </p>
        )}
        {turn.vehicles.length > 0 && (
          <ul className="grid gap-2 @xl:grid-cols-2 @xl:gap-3">
            {turn.vehicles.map((vehicle) => (
              <li key={vehicle.event_id} className="animate-arrive">
                <button
                  type="button"
                  onClick={() => onOpen(vehicle)}
                  className="flex w-full items-center gap-3.5 rounded-lg border p-2.5 text-left transition-colors outline-none hover:bg-muted focus-visible:border-ring"
                >
                  <VehiclePicture
                    path={vehicle.images.vehicle}
                    alt=""
                    className="size-16 @xl:size-20"
                    fit="cover"
                  />
                  <span className="flex min-w-0 flex-col gap-1.5">
                    <span className="flex items-baseline gap-2 text-sm font-medium">
                      {TYPE_NAMES[vehicle.vehicle_type]}
                      <Confidence value={vehicle.type_confidence} />
                    </span>
                    <Plate plate={vehicle.plate} />
                    <span className="text-xs text-muted-foreground tabular-nums">
                      {vehicle.camera_name}, {dayAndTime(vehicle.last_seen_at)}
                    </span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

/** The box for the next question. `compact` is one line high, `bare` has no border of its own. */
export function Composer({
  compact = false,
  bare = false,
  onFocus,
}: {
  compact?: boolean;
  bare?: boolean;
  onFocus?: () => void;
}) {
  const { busy, ask, stop } = useSearch();
  const [text, setText] = useState("");
  const ready = text.trim().length > 0 && !busy;

  function send(event?: SubmitEvent) {
    event?.preventDefault();
    if (!ready) return;
    void ask(text.trim());
    setText("");
  }
  function key(event: KeyboardEvent) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      send();
    }
  }

  return (
    <form
      onSubmit={send}
      className={cn(
        "flex w-full rounded-2xl bg-background",
        !bare && "border border-input transition-colors focus-within:border-black",
        compact ? "items-end gap-2 p-1.5 pl-3" : "flex-col gap-2 p-3",
      )}
    >
      <textarea
        data-ask
        spellCheck={false}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={key}
        onFocus={onFocus}
        rows={compact ? 1 : 2}
        maxLength={2000}
        autoFocus={!compact}
        aria-label="Your question"
        placeholder={
          compact ? "Ask AI to find a vehicle" : "Describe a vehicle, a plate, a time or a place"
        }
        className={cn(
          "field-sizing-content w-full resize-none bg-transparent outline-none placeholder:text-muted-foreground",
          compact ? "max-h-28 py-1.5 text-sm" : "max-h-52 min-h-14 px-1.5 pt-1 text-base",
        )}
      />
      <div className={cn("flex items-center", compact ? "shrink-0" : "justify-between")}>
        {!compact && (
          <span className="px-1.5 text-xs text-muted-foreground">English or Roman Urdu</span>
        )}
        {busy ? (
          <Button
            type="button"
            size={compact ? "icon" : "icon-lg"}
            aria-label="Stop"
            onClick={stop}
            className="rounded-full"
          >
            <SquareIcon className="size-3.5 fill-current" />
          </Button>
        ) : (
          <Button
            type="submit"
            size={compact ? "icon" : "icon-lg"}
            aria-label="Ask"
            disabled={!ready}
            className="rounded-full"
          >
            <ArrowUpIcon />
          </Button>
        )}
      </div>
    </form>
  );
}

export function Caution() {
  return (
    <p className="text-center text-xs text-muted-foreground">
      AI can be wrong. Check the picture and plate before you act.
    </p>
  );
}
