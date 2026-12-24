"use client";

import { MaximizeIcon } from "lucide-react";
import { useRef } from "react";
import { Page, PageHeader, Panel } from "@/components/page";
import { Button } from "@/components/ui/button";
import { LiveEntries } from "@/features/dashboard/live-entries";
import { isWatching, useLive } from "@/features/live/live-provider";
import { LiveView } from "@/features/live/live-view";
import { RunLabel } from "@/features/live/run-label";
import { duration } from "@/lib/format";

const DEVICES: Record<string, string> = {
  cuda: "NVIDIA graphics card",
  intel: "Intel graphics",
  cpu: "Processor",
};

export function LiveCamera() {
  const { status } = useLive();
  const view = useRef<HTMLDivElement>(null);
  const watching = isWatching(status);
  return (
    <Page className="h-svh min-h-[40rem]">
      <PageHeader
        title="Live Camera"
        description={
          status?.once &&
          watching &&
          "A recorded road video plays one time, as if this camera were live."
        }
      >
        <RunLabel />
        <Button
          variant="outline"
          className="ml-2"
          disabled={!watching}
          onClick={() => view.current?.requestFullscreen()}
        >
          <MaximizeIcon data-icon="inline-start" />
          Full screen
        </Button>
      </PageHeader>
      <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)_23rem] gap-6 @max-[64rem]:grid-cols-1 @max-[64rem]:grid-rows-[auto_minmax(0,1fr)]">
        <div className="flex min-w-0 flex-col gap-4">
          <div
            ref={view}
            className="flex items-center overflow-hidden rounded-lg [&:fullscreen]:rounded-none [&:fullscreen]:bg-black"
          >
            <LiveView />
          </div>
          {watching && status && (
            <dl className="flex flex-wrap gap-x-8 gap-y-2 text-sm tabular-nums [&_dt]:text-muted-foreground [&>div]:flex [&>div]:gap-2">
              <div>
                <dt>Counted in this run</dt>
                <dd>{status.counted}</dd>
              </div>
              <div>
                <dt>Delay</dt>
                <dd>{duration(status.delay_ms)}</dd>
              </div>
              <div>
                <dt>Pictures a second</dt>
                <dd>{status.fps.toFixed(1)}</dd>
              </div>
              <div>
                <dt>Runs on</dt>
                <dd>{DEVICES[status.device ?? ""] ?? status.device}</dd>
              </div>
            </dl>
          )}
        </div>
        <Panel title="Seen now">
          <div className="min-h-0 flex-1 overflow-y-auto">
            <LiveEntries />
          </div>
        </Panel>
      </div>
    </Page>
  );
}
