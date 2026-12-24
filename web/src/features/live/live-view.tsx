"use client";

import { useState } from "react";
import Link from "next/link";
import { VideoOffIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { Spinner } from "@/components/ui/spinner";
import { isWatching, useLive } from "@/features/live/live-provider";
import { cn } from "@/lib/utils";

/** The camera picture with a box around each vehicle, as the pipeline sees it. */
export function LiveView({ className }: { className?: string }) {
  const { status } = useLive();
  const watching = isWatching(status);
  return (
    <div
      className={cn(
        "relative flex aspect-video w-full items-center justify-center bg-muted transition-colors duration-300",
        watching && "bg-black text-white",
        className,
      )}
    >
      {watching ? (
        <Stream key={status?.run_id} />
      ) : status?.state === "starting" ? (
        <span className="flex items-center gap-2 text-sm">
          <Spinner />
          {status.detail ?? "Starting"}
        </span>
      ) : (
        <Empty>
          <EmptyHeader>
            <EmptyMedia>
              <VideoOffIcon className="size-7 text-muted-foreground" />
            </EmptyMedia>
            <EmptyTitle>
              {status?.state === "error" ? "The pipeline stopped" : "The camera is off"}
            </EmptyTitle>
            <EmptyDescription className="text-muted-foreground">
              {status?.state === "error" ? status.detail : "Start the pipeline from Settings."}
            </EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <Button nativeButton={false} render={<Link href="/settings" />} variant="outline">
              Open Settings
            </Button>
          </EmptyContent>
        </Empty>
      )}
      {status?.state === "reconnecting" && (
        <span className="absolute inset-x-0 bottom-0 flex items-center gap-2 bg-black/80 px-4 py-2.5 text-sm">
          <Spinner />
          {status.detail}
        </span>
      )}
    </div>
  );
}

function Stream() {
  const [attempt, setAttempt] = useState(0);
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={`/api/pipeline/live.mjpeg?n=${attempt}`}
      alt="Live camera picture with a box around each vehicle"
      onError={() => setTimeout(() => setAttempt((n) => n + 1), 1000)}
      className="size-full object-contain"
    />
  );
}
