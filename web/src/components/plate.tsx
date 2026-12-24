import { cn } from "@/lib/utils";
import { PLATE_NAMES, percent, plateText } from "@/lib/format";
import type { Plate as PlateData } from "@/lib/types";

const SIZES = {
  sm: "h-6 min-w-16 rounded-[3px] border-[1.5px] px-1.5 text-base",
  md: "h-8 min-w-24 rounded-[4px] border-2 px-2.5 text-xl",
  lg: "h-16 min-w-44 rounded-md border-[3px] px-5 text-5xl",
};

/** A number plate, drawn like a real one. Dashed when the text is not certain. */
export function PlateText({
  text,
  unsure = false,
  size = "sm",
  className,
}: {
  text: string;
  unsure?: boolean;
  size?: keyof typeof SIZES;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex w-fit items-center justify-center border-black bg-white font-plate leading-none font-semibold whitespace-nowrap text-black tabular-nums",
        SIZES[size],
        unsure && "border-dashed border-neutral-400 text-neutral-500",
        className,
      )}
    >
      {plateText(text)}
    </span>
  );
}

/** The plate result of a vehicle with the model's confidence. */
export function Plate({ plate, size }: { plate: PlateData; size?: keyof typeof SIZES }) {
  if (plate.status === "read" && plate.text) {
    return (
      <span className="flex items-center gap-2">
        <PlateText text={plate.text} size={size} />
        <Confidence value={plate.confidence} />
      </span>
    );
  }
  if (plate.status === "unclear" && plate.text) {
    return (
      <span className="flex items-center gap-2">
        <PlateText text={plate.text} size={size} unsure />
        <span className="text-xs text-muted-foreground tabular-nums">
          Unclear {percent(plate.confidence)}
        </span>
      </span>
    );
  }
  return <span className="text-sm text-muted-foreground">{PLATE_NAMES[plate.status]}</span>;
}

export function Confidence({ value }: { value: number | null | undefined }) {
  if (value == null) return null;
  return (
    <span title="How sure the model is" className="text-xs text-muted-foreground tabular-nums">
      {percent(value)}
    </span>
  );
}
