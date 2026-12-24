import type { ReactNode } from "react";

/** One number with its name under it. */
export function Figure({
  value,
  name,
  note,
}: {
  value: ReactNode;
  name: string;
  note?: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1 px-5 py-4 @max-[48rem]:px-4">
      <span className="font-plate text-4xl leading-none font-medium whitespace-nowrap tabular-nums @max-[48rem]:text-3xl">
        {value}
      </span>
      <span className="text-sm">{name}</span>
      {note && <span className="text-xs text-muted-foreground tabular-nums">{note}</span>}
    </div>
  );
}
