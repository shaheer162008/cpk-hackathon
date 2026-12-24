import { useEffect, useState } from "react";

type Shown<T> = { item: T; leaving: boolean };

/** Keeps removed items for a moment, so that they can close smoothly. */
export function useLeaving<T extends { key: string }>(items: T[], ms = 320): Shown<T>[] {
  const [before, setBefore] = useState(items);
  const [shown, setShown] = useState<Shown<T>[]>(() =>
    items.map((item) => ({ item, leaving: false })),
  );
  if (items !== before) {
    setBefore(items);
    const now = new Map(items.map((item) => [item.key, item]));
    const kept = shown.map((s) => {
      const item = now.get(s.item.key);
      now.delete(s.item.key);
      return item ? { item, leaving: false } : { item: s.item, leaving: true };
    });
    setShown([...kept, ...[...now.values()].map((item) => ({ item, leaving: false }))]);
  }
  const anyLeaving = shown.some((s) => s.leaving);
  useEffect(() => {
    if (!anyLeaving) return;
    const timer = setTimeout(() => setShown((all) => all.filter((s) => !s.leaving)), ms);
    return () => clearTimeout(timer);
  }, [anyLeaving, shown, ms]);
  return shown;
}
