"use client";

import { useRef, useState, type DragEvent, type SubmitEvent } from "react";
import { UploadIcon } from "lucide-react";
import { Panel } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Field, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { api, message } from "@/lib/api";
import type { Camera } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Add an RTSP camera or, while developing, a video. */
export function AddSource({
  videosAllowed,
  onAdded,
}: {
  videosAllowed: boolean;
  onAdded: (camera: Camera) => void;
}) {
  return (
    <Panel title="Add a camera">
      <RtspForm onAdded={onAdded} />
      {videosAllowed && <VideoDrop onAdded={onAdded} />}
    </Panel>
  );
}

function RtspForm({ onAdded }: { onAdded: (camera: Camera) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const given = new FormData(form);
    setBusy(true);
    setError(undefined);
    try {
      onAdded(
        await api<Camera>("cameras", {
          body: { name: given.get("name"), rtsp_url: String(given.get("rtsp_url")).trim() },
        }),
      );
      form.reset();
    } catch (problem) {
      setError(message(problem));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="p-4">
      <FieldGroup className="gap-4">
        <div className="grid grid-cols-[1fr_2fr] gap-3">
          <Field>
            <FieldLabel htmlFor="camera-name">Name</FieldLabel>
            <Input id="camera-name" name="name" required maxLength={60} placeholder="North gate" />
          </Field>
          <Field>
            <FieldLabel htmlFor="rtsp">RTSP address</FieldLabel>
            <Input
              id="rtsp"
              name="rtsp_url"
              required
              maxLength={500}
              pattern="rtsps?://\S+"
              title="Starts with rtsp://"
              autoComplete="off"
              spellCheck={false}
              placeholder="rtsp://192.168.1.10:554/stream"
            />
          </Field>
        </div>
        {error && <FieldError>{error}</FieldError>}
        <Button type="submit" variant="outline" disabled={busy} className="self-start">
          {busy && <Spinner data-icon="inline-start" />}
          Add camera
        </Button>
      </FieldGroup>
    </form>
  );
}

function VideoDrop({ onAdded }: { onAdded: (camera: Camera) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  async function send(file: File | undefined) {
    if (!file || busy) return;
    const form = new FormData();
    form.set("file", file);
    setBusy(true);
    setError(undefined);
    try {
      onAdded(await api<Camera>("cameras/video", { body: form }));
    } catch (problem) {
      setError(message(problem));
    } finally {
      setBusy(false);
    }
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    void send(event.dataTransfer.files[0]);
  }

  return (
    <div className="flex flex-col gap-2 border-t p-4">
      <button
        type="button"
        onClick={() => input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
        className={cn(
          "flex flex-col items-center gap-2 rounded-lg border border-dashed border-input px-6 py-7 text-sm transition-colors outline-none hover:bg-muted focus-visible:border-ring",
          over && "border-solid border-black bg-muted",
        )}
      >
        {busy ? <Spinner className="size-5" /> : <UploadIcon className="size-5" />}
        <span className="font-medium">
          {busy ? "Adding the video" : "Drop a video here, or click to choose one"}
        </span>
        <span className="text-xs text-muted-foreground">
          For development and demos. It plays in a loop, like a live camera.
        </span>
      </button>
      <input
        ref={input}
        type="file"
        accept="video/mp4,video/quicktime,video/x-msvideo,video/x-matroska,video/webm,.mkv,.avi"
        className="hidden"
        onChange={(e) => {
          void send(e.target.files?.[0]);
          e.target.value = "";
        }}
      />
      {error && <FieldError>{error}</FieldError>}
    </div>
  );
}
