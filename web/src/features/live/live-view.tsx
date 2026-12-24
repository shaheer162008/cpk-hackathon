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

/** What to try once the video has played. */
const NEXT = [
  { href: "/detections", name: "See the vehicles" },
  { href: "/search", name: "Ask the AI" },
  { href: "/flag", name: "Report a stolen one" },
];

/** The camera picture with a box around each vehicle, as the pipeline sees it. */
export function LiveView({ className }: { className?: string }) {
  const { status } = useLive();
  const watching = isWatching(status);
  const finished = status?.state === "idle" && status.once && status.detail !== null;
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
              {status?.state === "error"
                ? "The pipeline stopped"
                : finished
                  ? status.detail
                  : "The camera is off"}
            </EmptyTitle>
            <EmptyDescription className="text-muted-foreground">
              {status?.state === "error"
                ? status.detail
                : finished
                  ? `${status.counted} vehicles were recorded. The video plays again after the next login.`
                  : "Start the pipeline from Settings."}
            </EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <div className="flex flex-wrap justify-center gap-2">
              {(finished ? NEXT : [{ href: "/settings", name: "Open Settings" }]).map((link) => (
                <Button
                  key={link.href}
                  nativeButton={false}
                  render={<Link href={link.href} />}
                  variant="outline"
                >
                  {link.name}
                </Button>
              ))}
            </div>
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
    <>
      {/* The picture covers this as soon as the first one arrives. */}
      <span className="absolute flex items-center gap-2 text-sm">
        <Spinner />
        Waiting for the first picture
      </span>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={`/api/pipeline/live.mjpeg?n=${attempt}`}
        alt="Live camera picture with a box around each vehicle"
        onError={() => setTimeout(() => setAttempt((n) => n + 1), 1000)}
        className="relative size-full object-contain text-transparent"
      />
    </>
  );
}
