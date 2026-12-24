"""Compares a run with a hand-checked list of the vehicles in a clip. Only for measuring."""

import json
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from app.events import Vehicle
from app.tracking import iou

Floats = tuple[float, float, float, float]


@dataclass(frozen=True)
class Known:
    """One real vehicle, checked by eye."""

    what: str
    type: str
    plate: str | None
    plate_view: str
    """clear, partly, unreadable or none: what a person can see in the clip."""
    path: list[tuple[float, float, float, float, float]]
    """Seconds, then the box."""
    side: str = "near"

    def at(self, t: float) -> Floats | None:
        times = [p[0] for p in self.path]
        if not times[0] - 0.05 <= t <= times[-1] + 0.05:
            return None
        i = min(max(bisect_left(times, t), 1), len(times) - 1)
        a, b = self.path[i - 1], self.path[i]
        if b[0] - a[0] > 0.6:
            return None  # Hidden in between.
        share = (t - a[0]) / (b[0] - a[0])
        x1, y1, x2, y2 = (p + (q - p) * share for p, q in zip(a[1:], b[1:], strict=True))
        return x1, y1, x2, y2


def load(file: Path) -> list[Known]:
    return [Known(**row) for row in json.loads(file.read_text("utf-8"))]


@dataclass
class Score:
    pairs: list[tuple[Known, list[Vehicle]]]
    """Each real vehicle with the events made for it. One event is right."""
    extra: list[Vehicle]
    """Events that belong to no vehicle on the list."""
    mixed: list[tuple[Vehicle, str]]
    """Events that also followed another vehicle for a while."""


def compare(known: list[Known], vehicles: list[Vehicle]) -> Score:
    found: dict[int, list[Vehicle]] = defaultdict(list)
    extra, mixed = [], []
    for vehicle in vehicles:
        votes: Counter[int] = Counter()
        for t, box in zip(vehicle.path.t, vehicle.path.box, strict=True):
            overlap = [(iou(there, box), i) for i, k in enumerate(known) if (there := k.at(t))]
            best = max(overlap, default=(0.0, 0))
            if best[0] > 0.35:
                votes[best[1]] += 1
        if votes:
            ranked = votes.most_common(2)
            found[ranked[0][0]].append(vehicle)
            if len(ranked) > 1 and ranked[1][1] > 0.2 * votes.total():
                mixed.append((vehicle, f"{known[ranked[0][0]].what} + {known[ranked[1][0]].what}"))
        else:
            extra.append(vehicle)
    return Score([(k, found[i]) for i, k in enumerate(known)], extra, mixed)
