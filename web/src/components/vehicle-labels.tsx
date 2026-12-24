import { Badge } from "@/components/ui/badge";
import type { Vehicle } from "@/lib/types";

/** Why a result is not complete. */
export function VehicleNotes({ vehicle }: { vehicle: Vehicle }) {
  if (vehicle.notes.length === 0) return null;
  return <span className="text-xs text-muted-foreground">{vehicle.notes.join(", ")}</span>;
}

/** Short facts that need attention: wrong way first, then why a result is not complete. */
export function VehicleLabels({ vehicle }: { vehicle: Vehicle }) {
  if (!vehicle.wrong_way && vehicle.notes.length === 0) return null;
  return (
    <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
      {vehicle.wrong_way && <Badge variant="destructive">Wrong Way</Badge>}
      {vehicle.notes.join(", ")}
    </span>
  );
}
