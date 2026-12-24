"use client";

import { useState } from "react";
import { PlayIcon, SquareIcon, Trash2Icon } from "lucide-react";
import { mutate } from "swr";
import { Page, PageHeader, Panel } from "@/components/page";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { Spinner } from "@/components/ui/spinner";
import { Switch } from "@/components/ui/switch";
import { toast } from "@/components/ui/toast";
import { chime } from "@/features/alerts/chime";
import { useLive } from "@/features/live/live-provider";
import { RunLabel } from "@/features/live/run-label";
import { AddSource } from "@/features/settings/add-source";
import { LoginVideo } from "@/features/settings/login-video";
import { RoadSides } from "@/features/settings/road-sides";
import { api, message, useApi } from "@/lib/api";
import { setSound, useSound } from "@/lib/preferences";
import type { Camera, CameraList, PipelineStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

export function Settings() {
  const { status } = useLive();
  const { data, error } = useApi<CameraList>("cameras");
  const [chosen, setChosen] = useState<string>();
  const [busy, setBusy] = useState(false);
  const cameras = data?.cameras ?? [];
  const active = status !== null && status.state !== "idle" && status.state !== "error";
  const inUse = active ? status.camera_id : null;
  const camera = cameras.find((c) => c.camera_id === (chosen ?? inUse)) ?? cameras[0];

  async function run(path: "start" | "stop", body?: unknown) {
    setBusy(true);
    try {
      await api<PipelineStatus>(`pipeline/${path}`, { method: "POST", body });
    } catch (problem) {
      toast.add({
        type: "error",
        title: path === "start" ? "The pipeline did not start" : "The pipeline did not stop",
        description: message(problem),
      });
    } finally {
      setBusy(false);
    }
  }

  async function remove(item: Camera) {
    try {
      await api(`cameras/${item.camera_id}`, { method: "DELETE" });
      setChosen(undefined);
      await mutate("cameras");
    } catch (problem) {
      toast.add({ type: "error", title: "Not removed", description: message(problem) });
    }
  }

  return (
    <Page>
      <PageHeader title="Settings">
        <RunLabel />
        {active ? (
          <Button variant="outline" className="ml-2" disabled={busy} onClick={() => run("stop")}>
            {busy ? <Spinner data-icon="inline-start" /> : <SquareIcon data-icon="inline-start" />}
            Stop pipeline
          </Button>
        ) : (
          <Button
            className="ml-2"
            disabled={busy || !camera}
            onClick={() => camera && run("start", { camera_id: camera.camera_id })}
          >
            {busy ? <Spinner data-icon="inline-start" /> : <PlayIcon data-icon="inline-start" />}
            Start pipeline
          </Button>
        )}
      </PageHeader>
      {status?.state === "error" && (
        <p role="alert" className="text-sm text-destructive">
          {status.detail}
        </p>
      )}
      <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)] items-start gap-6">
        <div className="flex min-w-0 flex-col gap-6">
          <Panel title="Camera">
            {error && (
              <Empty className="py-10">
                <EmptyHeader>
                  <EmptyTitle>The cameras could not be read</EmptyTitle>
                  <EmptyDescription>{message(error)}</EmptyDescription>
                </EmptyHeader>
              </Empty>
            )}
            {data && cameras.length === 0 && (
              <Empty className="py-10">
                <EmptyHeader>
                  <EmptyTitle>No camera yet</EmptyTitle>
                  <EmptyDescription>Add its RTSP address below.</EmptyDescription>
                </EmptyHeader>
              </Empty>
            )}
            <ul className="divide-y">
              {cameras.map((item) => {
                const selected = item.camera_id === camera?.camera_id;
                return (
                  <li key={item.camera_id} className="flex items-center gap-2 pr-3">
                    <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-3 px-4 py-3.5">
                      <input
                        type="radio"
                        name="camera"
                        checked={selected}
                        disabled={active && item.camera_id !== inUse}
                        onChange={() => setChosen(item.camera_id)}
                        className="size-4 shrink-0 accent-black"
                      />
                      <span
                        className={cn(
                          "flex min-w-0 flex-col text-sm",
                          active && item.camera_id !== inUse && "opacity-50",
                        )}
                      >
                        <span className="flex items-center gap-2 font-medium">
                          {item.name}
                          {item.reverse && <Badge variant="outline">Test: reversed</Badge>}
                        </span>
                        <span className="truncate text-xs text-muted-foreground">
                          {item.source_kind === "video"
                            ? "Video, plays in a loop: "
                            : "RTSP camera: "}
                          {item.source_label}
                        </span>
                      </span>
                    </label>
                    {!item.is_default && item.camera_id !== inUse && (
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={`Remove ${item.name}`}
                        onClick={() => remove(item)}
                      >
                        <Trash2Icon />
                      </Button>
                    )}
                  </li>
                );
              })}
            </ul>
          </Panel>
          {data && (
            <AddSource
              videosAllowed={data.videos_allowed}
              onAdded={(added) => {
                setChosen(active ? undefined : added.camera_id);
                void mutate("cameras");
              }}
            />
          )}
          {data?.videos_allowed && <LoginVideo cameras={cameras} />}
          <Panel title="Alert sound">
            <AlertSound />
          </Panel>
          <Panel title="Records">
            <div className="flex items-center justify-between gap-6 p-4 text-sm">
              <p className="text-muted-foreground">
                Delete all recorded vehicles, their pictures and alerts. Reports stay.
              </p>
              <ClearRecords />
            </div>
          </Panel>
        </div>
        {camera && <RoadSides key={camera.camera_id} camera={camera} active={active} />}
      </div>
    </Page>
  );
}

function AlertSound() {
  const on = useSound();
  return (
    <div className="flex items-center gap-4 p-4 text-sm">
      <label className="flex flex-1 cursor-pointer items-center gap-3">
        <Switch checked={on} onCheckedChange={setSound} />
        Play a soft sound when a stolen vehicle is seen
      </label>
      <Button variant="ghost" size="sm" disabled={!on} onClick={chime}>
        Try it
      </Button>
    </div>
  );
}

function ClearRecords() {
  async function clear() {
    try {
      await api("vehicles", { method: "DELETE" });
      toast.add({ type: "success", title: "Records cleared" });
    } catch (problem) {
      toast.add({ type: "error", title: "Nothing was deleted", description: message(problem) });
    }
  }
  return (
    <AlertDialog>
      <AlertDialogTrigger render={<Button variant="outline" className="shrink-0" />}>
        Clear records
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Clear all records?</AlertDialogTitle>
          <AlertDialogDescription>
            Every recorded vehicle, picture and alert is deleted. This cannot be undone.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Keep records</AlertDialogCancel>
          <AlertDialogAction variant="destructive" onClick={clear}>
            Clear records
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
