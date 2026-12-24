"""Decides whether a recorded vehicle may be one that was reported stolen."""

from typing import Literal

from app.colours import same_colour
from app.contracts import CaptureEvent, PlateStatus, Report
from app.plates import normalize

Level = Literal["exact", "possible"]
# Letters and digits that look alike on a dirty or distant plate.
ALIKE = ["O0QD", "I1L", "B8", "S5", "Z2", "G6", "VY", "MNW", "T7", "A4"]


def _close(a: str, b: str) -> bool:
    """The same length, with one character different, or two that are easily mixed up."""
    if len(a) != len(b):
        return False
    wrong = [(x, y) for x, y in zip(a, b, strict=True) if x != y]
    alike = [p for p in wrong if any(p[0] in group and p[1] in group for group in ALIKE)]
    return len(wrong) <= 1 or (len(wrong) == 2 and len(alike) == 2)


def _same(wanted: str | None, seen: str | None) -> bool:
    if not wanted:
        return True
    return bool(seen) and (wanted.lower() in seen.lower() or seen.lower() in wanted.lower())


def match(report: Report, event: CaptureEvent) -> Level | None:
    if report.event_id == event.event_id:
        return "exact"
    if report.plate:
        wanted, seen = normalize(report.plate), normalize(event.plate.text or "")
        if not seen:
            return None
        if wanted == seen:
            return "exact" if event.plate.status is PlateStatus.READ else "possible"
        return "possible" if len(wanted) >= 4 and _close(wanted, seen) else None
    # Without a plate only a full match of the description counts, and never as certain.
    if event.details.status != "done" or event.details.sample:
        return None
    if report.vehicle_type and report.vehicle_type != event.vehicle_type:
        return None
    details = event.details
    same = (
        _same(report.make, details.make)
        and _same(report.model, details.model)
        and (not report.colour or same_colour(report.colour, details.colour or ""))
    )
    return "possible" if same and (report.make or report.model or report.colour) else None
