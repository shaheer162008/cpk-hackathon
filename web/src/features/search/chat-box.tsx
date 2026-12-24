"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronDownIcon, MaximizeIcon, SquarePenIcon } from "lucide-react";
import { Panel } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { Caution, Composer, Conversation, Examples } from "@/features/search/chat";
import { useSearch } from "@/features/search/search-provider";
import { cn } from "@/lib/utils";

/** The same chat as the AI Search page, as a panel of the dashboard. */
export function ChatPanel({ className }: { className?: string }) {
  const { turns } = useSearch();
  return (
    <Panel title="Ask AI" action={<ChatActions />} className={className}>
      {turns.length > 0 ? (
        <Conversation />
      ) : (
        <div className="@container flex min-h-0 flex-1 flex-col items-center justify-center gap-5 overflow-hidden px-6 text-center">
          <div className="flex flex-col gap-1.5">
            <p className="text-xl font-medium tracking-tight">Which vehicle are you looking for?</p>
            <p className="text-sm text-muted-foreground">
              Ask in English or Roman Urdu about a plate, a type, a colour or a time.
            </p>
          </div>
          <Examples className="max-w-xl justify-center @max-sm:[&>:nth-child(n+3)]:hidden" />
        </div>
      )}
      <div className="mx-auto flex w-full max-w-3xl shrink-0 flex-col gap-2 px-4 pb-3">
        <Composer compact />
        <Caution />
      </div>
    </Panel>
  );
}

/**
 * The chat on every other page, always in the same corner. It is one line high until the operator
 * uses it. It lies inside the page's own area, so a stolen vehicle alert moves it aside.
 */
export function ChatBox() {
  const path = usePathname();
  const { turns } = useSearch();
  // On the next page it is small again, so that it covers nothing. The conversation stays.
  const [openOn, setOpenOn] = useState<string | null>(null);
  const open = openOn === path;
  if (path === "/" || path.startsWith("/search")) return null;
  return (
    <div className="sticky bottom-0 z-30 h-0">
      <section
        aria-label="Ask AI"
        onKeyDown={(event) => {
          if (event.key === "Escape") setOpenOn(null);
        }}
        className={cn(
          "absolute right-8 bottom-6 flex max-w-[calc(100%-4rem)] flex-col rounded-2xl border border-input bg-background shadow-[0_8px_30px_rgb(0_0_0/0.12)] transition-[width,border-color] duration-300 ease-out focus-within:border-black",
          open ? "w-105" : "w-80",
        )}
      >
        <div
          inert={!open}
          className={cn(
            "grid transition-[grid-template-rows,opacity] duration-300 ease-out",
            open ? "grid-rows-[1fr]" : "grid-rows-[0fr] opacity-0",
          )}
        >
          <div className="min-h-0 overflow-hidden">
            <div className="flex h-[min(34rem,calc(100svh-9rem))] flex-col">
              <div className="flex h-12 shrink-0 items-center justify-between border-b pr-2 pl-4">
                <h2 className="text-base font-semibold">Ask AI</h2>
                <div className="flex items-center">
                  <ChatActions />
                  <IconAction name="Make it small" onClick={() => setOpenOn(null)}>
                    <ChevronDownIcon />
                  </IconAction>
                </div>
              </div>
              {turns.length > 0 ? (
                <Conversation />
              ) : (
                <div className="flex flex-1 flex-col justify-end gap-3 p-4">
                  <p className="text-sm text-muted-foreground">
                    Ask in English or Roman Urdu about a plate, a type, a colour or a time.
                  </p>
                  <Examples />
                </div>
              )}
            </div>
          </div>
        </div>
        <div className={cn("transition-colors duration-300", open && "border-t")}>
          <Composer compact bare onFocus={() => setOpenOn(path)} />
        </div>
      </section>
    </div>
  );
}

function ChatActions() {
  const { turns, busy, clear } = useSearch();
  return (
    <div className="flex items-center">
      {turns.length > 0 && (
        <IconAction name="New search" disabled={busy} onClick={clear}>
          <SquarePenIcon />
        </IconAction>
      )}
      <Tooltip>
        <TooltipTrigger
          render={
            <Button
              variant="ghost"
              size="icon"
              nativeButton={false}
              aria-label="Open the full chat"
              render={<Link href="/search" />}
            />
          }
        >
          <MaximizeIcon />
        </TooltipTrigger>
        <TooltipContent>Open the full chat</TooltipContent>
      </Tooltip>
    </div>
  );
}

function IconAction({
  name,
  ...props
}: { name: string } & Omit<React.ComponentProps<typeof Button>, "variant" | "size">) {
  return (
    <Tooltip>
      <TooltipTrigger
        render={<Button variant="ghost" size="icon" aria-label={name} {...props} />}
      />
      <TooltipContent>{name}</TooltipContent>
    </Tooltip>
  );
}
