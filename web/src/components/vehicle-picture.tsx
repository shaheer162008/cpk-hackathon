import { cn } from "@/lib/utils";
import { picture } from "@/lib/format";

/** A saved picture, shown whole on grey. The files are already small and never change. */
export function VehiclePicture({
  path,
  alt,
  className,
  fit = "contain",
}: {
  path: string;
  alt: string;
  className?: string;
  fit?: "contain" | "cover";
}) {
  return (
    <span className={cn("block shrink-0 overflow-hidden rounded-md bg-muted", className)}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={picture(path)}
        alt={alt}
        loading="lazy"
        decoding="async"
        className={cn("size-full", fit === "cover" ? "object-cover" : "object-contain")}
      />
    </span>
  );
}
