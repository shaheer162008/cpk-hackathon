import { useSyncExternalStore } from "react";

/** Choices that belong to this browser, not to the system. */
const SOUND = "alert-sound";
const listeners = new Set<() => void>();

export function soundIsOn(): boolean {
  return localStorage.getItem(SOUND) !== "off";
}

export function setSound(on: boolean): void {
  localStorage.setItem(SOUND, on ? "on" : "off");
  listeners.forEach((tell) => tell());
}

function subscribe(tell: () => void) {
  listeners.add(tell);
  window.addEventListener("storage", tell);
  return () => {
    listeners.delete(tell);
    window.removeEventListener("storage", tell);
  };
}

export function useSound(): boolean {
  return useSyncExternalStore(subscribe, soundIsOn, () => true);
}
