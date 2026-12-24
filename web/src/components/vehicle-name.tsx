import { Confidence } from "@/components/plate";
import { Badge } from "@/components/ui/badge";
import { TYPE_NAMES, capital, makeAndModel } from "@/lib/format";
import type { Vehicle } from "@/lib/types";
import { cn } from "@/lib/utils";

const UNKNOWN = {
  pending: "Make pending",
  done: "Make not visible",
  failed: "Make not available",
};

/**
 * What a vehicle is, in two lines: "Suzuki Mehran" and under it "Car 92%, white". While the make
 * is not known the type takes the first line, so that every vehicle has a name.
 */
export function VehicleName({ vehicle, className }: { vehicle: Vehicle; className?: string }) {
  const { details } = vehicle;
  const name = makeAndModel(details);
  const type = (
    <>
      {TYPE_NAMES[vehicle.vehicle_type]} <Confidence value={vehicle.type_confidence} />
    </>
  );
  return (
    <span className={cn("flex min-w-0 flex-col gap-0.5", className)}>
      <span className="flex min-w-0 items-center gap-2 text-base leading-snug font-semibold">
        <span
          className="truncate"
          title={name && details.certainty ? `AI estimate: ${details.certainty}` : undefined}
        >
          {name ?? type}
        </span>
        {details.sample && <Badge variant="outline">Sample</Badge>}
      </span>
      <span className="text-sm text-muted-foreground">
        {name ? type : UNKNOWN[details.status]}
        {details.colour && `, ${details.colour}`}
      </span>
    </span>
  );
}

/** Make and model alone, for a table that has its own column for the type. */
export function MakeAndModel({ vehicle }: { vehicle: Vehicle }) {
  const { details } = vehicle;
  const name = makeAndModel(details);
  const waiting = { pending: "Pending", done: "Not visible", failed: "Not available" };
  return (
    <span className="flex flex-col gap-0.5">
      <span
        className={cn(
          "flex items-center gap-2",
          name ? "text-base font-semibold whitespace-nowrap" : "text-sm",
        )}
        title={name && details.certainty ? `AI estimate: ${details.certainty}` : undefined}
      >
        {name ?? <span className="text-muted-foreground">{waiting[details.status]}</span>}
        {details.sample && <Badge variant="outline">Sample</Badge>}
      </span>
      {details.colour && (
        <span className="text-sm text-muted-foreground">{capital(details.colour)}</span>
      )}
    </span>
  );
}
