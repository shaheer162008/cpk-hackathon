"""One frame in, changed vehicles out. Used live and when measuring accuracy."""

import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from app.contracts import Side
from app.events import Change, EventManager, Work
from app.images import Image, main_colour
from app.models import PlateModels, TypeClassifier, VehicleDetector
from app.road import RoadFinder
from app.tracking import Detection, find_riders


@dataclass
class Models:
    """Loading takes several seconds, so they are loaded once and shared by every run."""

    detector: VehicleDetector
    types: TypeClassifier
    plates: PlateModels

    @classmethod
    def load(cls, folder: Path) -> "Models":
        return cls(VehicleDetector(folder), TypeClassifier(folder), PlateModels(folder))


class Engine:
    def __init__(
        self,
        models: Models,
        sides: list[Side] | None,
        *,
        road: RoadFinder | None = None,
        looped: bool = False,
        background: Callable[[Work], object] | None = None,
    ) -> None:
        self._detector = models.detector
        self.events = EventManager(
            models.plates, models.types, sides, road=road, looped=looped, background=background
        )
        self.last_ms = 0.0

    def frame(self, image: Image, at: datetime, t: float) -> tuple[list[Detection], list[Change]]:
        started = time.perf_counter()
        detections = find_riders(self._detector.find(image))
        detections = [
            replace(d, colour=main_colour(image, d.box, d.kind, d.rider)) for d in detections
        ]
        changes = self.events.update(image, at, t, detections)
        self.last_ms = (time.perf_counter() - started) * 1000
        return detections, changes
