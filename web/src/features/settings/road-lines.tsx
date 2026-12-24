"use client";

import { useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import type { Side } from "@/lib/types";

type Corner = { side: string; index: number };
type Move = { corner: Corner; to: [number, number] };

const STEPS: Record<string, [number, number]> = {
  ArrowLeft: [-0.005, 0],
  ArrowRight: [0.005, 0],
  ArrowUp: [0, -0.005],
  ArrowDown: [0, 0.005],
};
const within = (value: number) => Math.round(Math.min(1, Math.max(0, value)) * 10_000) / 10_000;

function moved(sides: Side[], move: Move | null): Side[] {
  if (!move) return sides;
  return sides.map((side) =>
    side.side_id === move.corner.side
      ? { ...side, zone: side.zone.with(move.corner.index, move.to) }
      : side,
  );
}

/** The edges of each road side over the camera picture. The corners can be dragged. */
export function RoadLines({
  sides,
  onChange,
}: {
  sides: Side[];
  onChange: (sides: Side[]) => Promise<void>;
}) {
  const area = useRef<HTMLDivElement>(null);
  const [move, setMove] = useState<Move | null>(null);
  const shown = moved(sides, move);

  function drag(corner: Corner, event: PointerEvent) {
    const box = area.current?.getBoundingClientRect();
    if (!box || !event.currentTarget.hasPointerCapture(event.pointerId)) return;
    const x = within((event.clientX - box.left) / box.width);
    const y = within((event.clientY - box.top) / box.height);
    setMove({ corner, to: [x, y] });
  }
  async function drop() {
    if (!move) return;
    // The new line stays drawn until the saved one arrives.
    await onChange(moved(sides, move));
    setMove(null);
  }
  function step(corner: Corner, [x, y]: [number, number], event: KeyboardEvent) {
    const by = STEPS[event.key];
    if (!by) return;
    event.preventDefault();
    void onChange(moved(sides, { corner, to: [within(x + by[0]), within(y + by[1])] }));
  }

  return (
    <div ref={area} className="absolute inset-0">
      <svg viewBox="0 0 1 1" preserveAspectRatio="none" className="absolute inset-0 size-full">
        {shown.map((side) => (
          <polygon
            key={side.side_id}
            points={side.zone.map((p) => p.join(",")).join(" ")}
            vectorEffect="non-scaling-stroke"
            strokeWidth={2}
            className="fill-white/15 stroke-white"
          />
        ))}
      </svg>
      {shown.flatMap((side) =>
        side.zone.map((point, index) => {
          const corner = { side: side.side_id, index };
          return (
            <button
              key={`${side.side_id}-${index}`}
              type="button"
              aria-label={`Corner ${index + 1} of ${side.name}. Use the arrow keys to move it`}
              style={{ left: `${point[0] * 100}%`, top: `${point[1] * 100}%` }}
              onPointerDown={(event) => event.currentTarget.setPointerCapture(event.pointerId)}
              onPointerMove={(event) => drag(corner, event)}
              onPointerUp={drop}
              onPointerCancel={() => setMove(null)}
              onKeyDown={(event) => step(corner, point, event)}
              className="group absolute flex size-6 -translate-1/2 cursor-grab! touch-none items-center justify-center rounded-full outline-none active:cursor-grabbing!"
            >
              <span className="size-3 rounded-full border-2 border-black bg-white transition-transform duration-200 group-hover:scale-140 group-focus-visible:scale-140" />
            </button>
          );
        }),
      )}
    </div>
  );
}
