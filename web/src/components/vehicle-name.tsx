import { Confidence } from "@/components/plate";
import { Badge } from "@/components/ui/badge";
import { NOT_CONFIRMED, TYPE_NAMES, capital, makeAndModel } from "@/lib/format";
import type { Details, Vehicle } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Why a vehicle has no name. A picture that is not clear enough is said plainly, never guessed. */
function Unnamed({ status }: { status: Details["status"] }) {
  return status === "done" ? (
    <strong className="font-semibold text-foreground" title={NOT_CONFIRMED}>
      Make not confirmed
    </strong>
  ) : (
    { pending: "Make pending", failed: "Make not available" }[status]
  );
}

/** Damage and what the owner has added, such as a sticker. Nothing when the AI saw neither. */
function VehicleMarks({ vehicle }: { vehicle: Vehicle }) {
  const { damage, decoration } = vehicle.details;
  const marks = [
    { name: "Damage", seen: damage },
    { name: "Decoration", seen: decoration },
  ].filter((mark) => mark.seen.length > 0);
  return marks.map(({ name, seen }) => (
    <span key={name} className="line-clamp-2 text-xs text-muted-foreground" title="AI estimate">
      <span className="font-medium text-foreground">{name}</span> {seen.join(", ")}
    </span>
  ));
}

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
        {name ? type : <Unnamed status={details.status} />}
        {details.colour && `, ${details.colour}`}
      </span>
      <VehicleMarks vehicle={vehicle} />
    </span>
  );
}

/** Make and model alone, for a table that has its own column for the type. */
export function MakeAndModel({ vehicle }: { vehicle: Vehicle }) {
  const { details } = vehicle;
  const name = makeAndModel(details);
  return (
    <span className="flex flex-col gap-0.5">
      <span
        className={cn(
          "flex items-center gap-2",
          name ? "text-base font-semibold whitespace-nowrap" : "text-sm",
        )}
        title={name && details.certainty ? `AI estimate: ${details.certainty}` : undefined}
      >
        {name ?? (
          <span className="text-muted-foreground">
            <Unnamed status={details.status} />
          </span>
        )}
        {details.sample && <Badge variant="outline">Sample</Badge>}
      </span>
      {details.colour && (
        <span className="text-sm text-muted-foreground">{capital(details.colour)}</span>
      )}
      <VehicleMarks vehicle={vehicle} />
    </span>
  );
}
