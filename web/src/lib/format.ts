import type { Details, Direction, PlateStatus, VehicleType } from "./types";

export const TYPE_NAMES: Record<VehicleType, string> = {
  car: "Car",
  two_wheeler: "Two Wheeler",
  three_wheeler: "Three Wheeler",
  htv: "Heavy Traffic Vehicle",
  van: "Van",
  pickup: "Pickup",
  emergency: "Emergency Vehicle",
};

export const VEHICLE_TYPES = Object.keys(TYPE_NAMES) as VehicleType[];

export const PLATE_NAMES: Record<PlateStatus, string> = {
  read: "Read",
  unclear: "Unclear",
  missing: "No plate",
  checking: "Checking",
};

export const DIRECTION_NAMES: Record<Direction, string> = {
  towards: "Towards the camera",
  away: "Away from the camera",
  left_to_right: "Left to right",
  right_to_left: "Right to left",
  any: "Any direction",
};

/** Shown instead of a guess. */
export const NOT_CONFIRMED = "Not confirmed: the picture is not clear enough";

/** "Suzuki Mehran", or null while neither is known. */
export function makeAndModel(vehicle: Pick<Details, "make" | "model">): string | null {
  return [vehicle.make, vehicle.model].filter(Boolean).join(" ") || null;
}

export function capital(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function percent(share: number | null | undefined): string {
  return share == null ? "" : `${Math.round(share * 100)}%`;
}

/** 420 ms, 1.2 s */
export function duration(ms: number | null | undefined): string {
  if (ms == null) return "";
  return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`;
}

/** Puts a space between letters and digits, as on a real plate: T3855 is shown as T 3855. */
export function plateText(text: string): string {
  return text.replace(/([A-Z])(?=\d)|(\d)(?=[A-Z])/g, "$& ");
}

const clock = new Intl.DateTimeFormat("en-GB", {
  hour: "numeric",
  minute: "2-digit",
  second: "2-digit",
  hour12: true,
});
const day = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" });

export function time(iso: string): string {
  return clock.format(new Date(iso));
}

export function dayAndTime(iso: string, now = new Date()): string {
  const at = new Date(iso);
  if (at.toDateString() === now.toDateString()) return time(iso);
  return `${day.format(at)}, ${clock.format(at)}`;
}

export function picture(path: string): string {
  return `/api/pipeline/media/${path}`;
}
