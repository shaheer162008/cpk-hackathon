"use client";

import { useState, type SubmitEvent } from "react";
import { SparklesIcon } from "lucide-react";
import { mutate } from "swr";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import { toast } from "@/components/ui/toast";
import { api, message } from "@/lib/api";
import { TYPE_NAMES, VEHICLE_TYPES, plateText } from "@/lib/format";
import type { ReportDraft, ReportDraftAnswer } from "@/lib/search";
import type { Report, ReportInput, Vehicle } from "@/lib/types";
import { cn } from "@/lib/utils";

const TYPES = [{ value: "", label: "Any type" }].concat(
  VEHICLE_TYPES.map((value) => ({ value, label: TYPE_NAMES[value] })),
);

/** Report a vehicle to look for. Given a recorded vehicle, the form starts with what is known. */
export function ReportDialog({
  open,
  onOpenChange,
  vehicle,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  vehicle?: Vehicle;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[calc(100svh-2rem)] gap-5 overflow-y-auto p-6 sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Report a stolen vehicle</DialogTitle>
          <DialogDescription>
            An alert appears whenever a camera sees it, until you mark it as caught.
          </DialogDescription>
        </DialogHeader>
        <ReportForm vehicle={vehicle} onDone={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  );
}

type Fields = Record<"plate" | "vehicle_type" | "make" | "model" | "colour" | "note", string>;

function start(vehicle?: Vehicle): Fields {
  const known = vehicle?.details.sample ? undefined : vehicle?.details;
  return {
    plate: vehicle?.plate.text ? plateText(vehicle.plate.text) : "",
    vehicle_type: vehicle?.vehicle_type ?? "",
    make: known?.make ?? "",
    model: known?.model ?? "",
    colour: known?.colour ?? "",
    note: "",
  };
}

function ReportForm({ vehicle, onDone }: { vehicle?: Vehicle; onDone: () => void }) {
  const [fields, setFields] = useState<Fields>(() => start(vehicle));
  const [filled, setFilled] = useState<ReadonlySet<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  function change(name: keyof Fields, value: string) {
    setFields((now) => ({ ...now, [name]: value }));
    setFilled((now) => new Set([...now].filter((n) => n !== name)));
  }
  /** What the AI understood replaces a field. What was not said stays as it is. */
  function fill(draft: ReportDraft) {
    const said = Object.entries(draft).filter(([, value]) => value) as [keyof Fields, string][];
    const shown = said.map(([n, v]) => [n, n === "plate" ? plateText(v) : v] as const);
    setFields((now) => ({ ...now, ...Object.fromEntries(shown) }));
    setFilled(new Set(said.map(([name]) => name)));
    setError(undefined);
  }
  const box = (name: keyof Fields) => ({
    id: name,
    name,
    value: fields[name],
    autoComplete: "off",
    className: cn("transition-colors duration-300", filled.has(name) && "border-black bg-muted"),
    onChange: (event: { target: { value: string } }) => change(name, event.target.value),
  });

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = (name: keyof Fields) => fields[name].trim() || null;
    const report: ReportInput = {
      plate: text("plate"),
      vehicle_type: text("vehicle_type") as ReportInput["vehicle_type"],
      make: text("make"),
      model: text("model"),
      colour: text("colour"),
      note: text("note"),
      event_id: vehicle?.event_id ?? null,
    };
    if (!report.plate && !report.make && !report.model && !report.colour && !report.event_id) {
      setError("Enter a number plate, or at least a make, model or colour.");
      return;
    }
    setBusy(true);
    setError(undefined);
    try {
      const saved = await api<Report>("reports", { body: report });
      await mutate((key) => typeof key === "string" && key.startsWith("reports"));
      toast.add({
        type: "success",
        title: "Vehicle reported",
        description:
          saved.sightings > 0
            ? `Already seen ${saved.sightings === 1 ? "once" : `${saved.sightings} times`} in the records.`
            : "Not seen yet. You will be alerted when it is.",
      });
      onDone();
    } catch (problem) {
      setError(message(problem));
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-5">
      {!vehicle && <DescribeBox onFill={fill} />}
      <form onSubmit={submit} className="flex flex-col gap-5">
        <FieldGroup className="gap-4">
          <div className="grid grid-cols-2 gap-4">
            <Field data-invalid={error ? true : undefined}>
              <FieldLabel htmlFor="plate">Number plate</FieldLabel>
              <Input
                {...box("plate")}
                maxLength={16}
                placeholder="ABC 123"
                className={cn(
                  box("plate").className,
                  "font-plate text-lg font-semibold uppercase placeholder:font-normal",
                )}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="vehicle_type">Type</FieldLabel>
              <Select
                items={TYPES}
                value={fields.vehicle_type}
                onValueChange={(value) => change("vehicle_type", value ?? "")}
              >
                <SelectTrigger
                  id="vehicle_type"
                  className={cn("w-full", filled.has("vehicle_type") && "border-black bg-muted")}
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {TYPES.map(({ value, label }) => (
                      <SelectItem key={value} value={value}>
                        {label}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>
          </div>
          <div className="grid grid-cols-3 gap-4">
            <Field>
              <FieldLabel htmlFor="make">Make</FieldLabel>
              <Input {...box("make")} maxLength={40} placeholder="Suzuki" />
            </Field>
            <Field>
              <FieldLabel htmlFor="model">Model</FieldLabel>
              <Input {...box("model")} maxLength={40} placeholder="Mehran" />
            </Field>
            <Field>
              <FieldLabel htmlFor="colour">Colour</FieldLabel>
              <Input {...box("colour")} maxLength={40} placeholder="Red" />
            </Field>
          </div>
          <Field>
            <FieldLabel htmlFor="note">Note</FieldLabel>
            <Textarea {...box("note")} maxLength={500} rows={3} />
            <FieldDescription>
              Shown with the alert. For example where and when it was taken.
            </FieldDescription>
          </Field>
          {error && <FieldError>{error}</FieldError>}
        </FieldGroup>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onDone}>
            Cancel
          </Button>
          <Button type="submit" disabled={busy}>
            {busy && <Spinner data-icon="inline-start" />}
            Report vehicle
          </Button>
        </DialogFooter>
      </form>
    </div>
  );
}

/** The operator says it in their own words and the AI fills in the form. It never submits it. */
function DescribeBox({ onFill }: { onFill: (draft: ReportDraft) => void }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState<{ text: string; problem: boolean }>();

  async function read() {
    setBusy(true);
    setSaid(undefined);
    try {
      const answer = await fetch("/api/report-draft", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      if (answer.status === 401) return window.location.replace("/login");
      if (!answer.ok) throw new Error();
      const { draft, problem } = (await answer.json()) as ReportDraftAnswer;
      onFill(draft);
      setSaid(
        problem
          ? {
              problem: true,
              text: `${problem} Only simple words were understood, so check every field.`,
            }
          : { problem: false, text: "Filled in below. Check it, then press Report vehicle." },
      );
    } catch {
      setSaid({ problem: true, text: "The AI could not be reached. Fill in the form by hand." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-2 rounded-lg border bg-muted/50 p-3">
      <Textarea
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey && text.trim().length > 2 && !busy) {
            event.preventDefault();
            void read();
          }
        }}
        rows={2}
        maxLength={1000}
        autoFocus
        spellCheck={false}
        aria-label="Describe the stolen vehicle in your own words"
        placeholder="Describe it in your own words. Laal Mehran, T 3855, kal raat Saddar se chori hui"
        className="min-h-14 resize-none border-0 bg-transparent p-1 shadow-none focus-visible:ring-0"
      />
      <div className="flex items-center justify-between gap-3">
        <p
          role="status"
          className={cn("text-xs text-muted-foreground", said?.problem && "text-destructive")}
        >
          {said?.text ?? "English or Roman Urdu"}
        </p>
        <Button
          type="button"
          size="sm"
          disabled={busy || text.trim().length < 3}
          onClick={read}
          className="shrink-0"
        >
          {busy ? <Spinner data-icon="inline-start" /> : <SparklesIcon data-icon="inline-start" />}
          Fill in with AI
        </Button>
      </div>
    </div>
  );
}
