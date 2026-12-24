"use client";

import Image from "next/image";
import { SquarePenIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Caution, Composer, Conversation, Examples } from "@/features/search/chat";
import { useSearch } from "@/features/search/search-provider";

export function Search() {
  const { turns, busy, clear } = useSearch();

  if (turns.length === 0) {
    return (
      <div className="flex min-h-svh animate-appear flex-col items-center justify-center gap-8 px-8 pb-24">
        <div className="flex flex-col items-center gap-5">
          <Image
            src="/emblem.png"
            alt=""
            width={269}
            height={308}
            priority
            className="h-20 w-auto"
          />
          <h1 className="text-3xl font-medium tracking-tight">
            Which vehicle are you looking for?
          </h1>
        </div>
        <div className="flex w-full max-w-2xl flex-col gap-4">
          <Composer />
          <Examples className="justify-center" />
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-svh flex-col">
      <header className="flex h-14 shrink-0 items-center justify-between px-8">
        <h1 className="text-base font-semibold">AI Search</h1>
        <Button variant="ghost" disabled={busy} onClick={clear}>
          <SquarePenIcon data-icon="inline-start" />
          New search
        </Button>
      </header>
      <Conversation />
      <div className="mx-auto flex w-full max-w-3xl shrink-0 flex-col gap-2.5 px-8 pb-6">
        <Composer />
        <Caution />
      </div>
    </div>
  );
}
