"""Turns tracked detections into capture events, one per vehicle pass."""

import logging
import math
from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from functools import partial
from itertools import pairwise
from queue import Empty, SimpleQueue
from statistics import median
from typing import ClassVar, Protocol
from uuid import uuid4

import numpy as np

from app.contracts import PlateResult, PlateStatus, Side, VehicleType, Zone
from app.images import (
    NO_IMAGE,
    Box,
    Image,
    PlateRead,
    PlateShot,
    VehicleShot,
    clarity,
    crop,
    cut_off,
)
from app.names import NOT_A_VEHICLE
from app.plates import PlatePicture, PlateRules, PlateVote, Read
from app.road import RoadFinder
from app.tracking import Detection, Tracker, covered

log = logging.getLogger("pipeline")


class PlateReader(Protocol):
    def read(self, vehicle: Image, nearer: Sequence[Box] = ()) -> PlateRead | None: ...

    def read_together(self, pictures: Sequence[PlatePicture]) -> Read | None: ...


class TypeScorer(Protocol):
    def scores(self, vehicle: Image) -> dict[str, float]: ...


@dataclass(frozen=True)
class EventRules:
    min_hits: int = 3
    """Frames a vehicle must appear in before it is counted."""
    min_evidence: float = 0.2
    """Detector confidence, added up over the seconds a vehicle is seen, before it is counted."""
    near_height: float = 0.125
    near_bike_height: float = 0.095
    """Height, as a share of the picture's, from which a vehicle is near enough to be counted.
    Far away, others hide it so often that one vehicle would look like several."""
    driven: float = 0.45
    """Distance from its first place, in its own sizes, from which a vehicle is not parked. A
    camera that shakes a little moves parked ones too."""
    far_seconds: float = 1.0
    """A vehicle that is still far away when the recording ends counts after this long in view."""
    lost_after_s: float = 1.6
    """Time out of view before the event is closed."""
    min_plate_width: int = 24
    """A plate that should be narrower than this, in pixels, is not looked for."""
    plate_looks_per_frame: int = 2
    type_looks: int = 4
    readable_width: int = 45
    """Plates narrower than this, in pixels, usually cannot be read even by a person."""
    plate_share: float = 0.22
    """Plate width as a share of the vehicle's width, seen from the front."""
    plate_share_bike: float = 0.35
    better_shot: float = 1.25
    """A new best picture must beat the last sent one by this factor."""
    plates: PlateRules = field(default_factory=PlateRules)


@dataclass
class Path:
    """Where a vehicle was, by the source's clock."""

    t: list[float] = field(default_factory=list)
    box: list[Box] = field(default_factory=list)
    colour: list["Colour"] = field(default_factory=list)

    def add(self, t: float, box: Box, colour: "Colour" = None) -> None:
        i = bisect_left(self.t, t)
        if i < len(self.t) and self.t[i] == t:
            return
        self.t.insert(i, t)
        self.box.insert(i, box)
        self.colour.insert(i, colour)

    def unbroken(self, gap: float = 0.6) -> tuple[list[float], list[Box]]:
        """The longest part without a gap. After a gap it may be another vehicle."""
        if not self.t:
            return [], []
        cuts = [i for i in range(1, len(self.t)) if self.t[i] - self.t[i - 1] > gap]
        parts = pairwise([0, *cuts, len(self.t)])
        first, end = max(parts, key=lambda part: self.t[part[1] - 1] - self.t[part[0]])
        return self.t[first:end], self.box[first:end]

    def usual_colour(self) -> "Colour":
        seen = [c for c in self.colour if c]
        return tuple(np.median(seen, axis=0).tolist()) if seen else None

    def colour_at(self, t: float, slack: float = 0.2) -> "Colour":
        """The nearest known colour, if it is from about that moment."""
        near = [
            (abs(self.t[i] - t), colour)
            for i in range(bisect_left(self.t, t - slack), bisect_right(self.t, t + slack))
            if (colour := self.colour[i])
        ]
        return min(near)[1] if near else None

    def at(self, t: float, slack: float = 0.15) -> tuple[float, ...] | None:
        if not self.t or t < self.t[0] - slack or t > self.t[-1] + slack:
            return None
        i = bisect_left(self.t, t)
        if i == 0:
            return self.box[0]
        if i == len(self.t):
            return self.box[-1]
        t0, t1 = self.t[i - 1], self.t[i]
        share = (t - t0) / (t1 - t0)
        return tuple(a + (b - a) * share for a, b in zip(self.box[i - 1], self.box[i], strict=True))


def _against(path: Path, direction: str) -> bool | None:
    """Whether this movement is against the direction, or None when it is too short to say."""
    t, boxes = path.unbroken()
    if len(boxes) < 6 or t[-1] - t[0] < 0.8:
        return None
    # The middle of three, so that one bad box at the start or end does not decide.
    x0, x1 = (median(_center(b)[0] for b in part) for part in (boxes[:3], boxes[-3:]))
    y0, y1 = (median(b[3] for b in part) for part in (boxes[:3], boxes[-3:]))
    size = math.sqrt(median(_area(b) for b in boxes))
    along = {
        "towards": y1 - y0,
        "away": y0 - y1,
        "left_to_right": x1 - x0,
        "right_to_left": x0 - x1,
    }[direction] / size
    # A camera that is held by hand drifts, and then a waiting vehicle seems to creep.
    # A vehicle that comes nearer moves little in the picture, one that crosses it moves a lot.
    driven = 0.35 if direction in ("towards", "away") else 1.2
    return along < -driven and along / (t[-1] - t[0]) < -0.22


@dataclass(eq=False)
class Vehicle:
    RECENT: ClassVar[int] = 300
    """Pictures that say which side it is on. A clip that plays often must not add up for ever."""
    PLAYS: ClassVar[int] = 9
    """Plays of a clip that say whether it drives the wrong way."""

    started_at: datetime
    last_seen_at: datetime
    last_t: float
    box: Box
    plate: PlateVote
    event_id: str = field(default_factory=lambda: str(uuid4()))
    loop: int = 0
    times_seen: int = 1
    hits: int = 0
    on: list[Side] = field(default_factory=list)
    """The side it was on in each picture."""
    driving: bool = False
    """Has moved by itself. A parked vehicle does not pass the camera, so it is not counted."""
    near: bool = False
    """Was near enough to be counted."""
    evidence: float = 0.0
    hidden_hits: int = 0
    """Frames in which another vehicle covered a good part of this one."""
    bike_scores: list[float] = field(default_factory=list)
    colour: tuple[float, float, float] | None = None
    path: Path = field(default_factory=Path)
    whole: dict[int, Path] = field(default_factory=lambda: defaultdict(Path))
    """For each play, the moments when all of it was in the picture, to judge its movement."""
    kinds: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    types: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    type_looks: int = 0
    type_look_score: float = 0.0
    shot: VehicleShot | None = None
    plate_shot: PlateShot | None = None
    last_look_t: float = -math.inf
    busy: bool = False
    """A plate or category check is still running."""
    sent: tuple[object, ...] | None = None
    sent_scores: tuple[float, float] = (0.0, 0.0)

    def expected(self, gap: float) -> tuple[tuple[float, float], tuple[float, float]]:
        """Where its middle should be `gap` seconds after it was last seen, and its speed."""
        x, y = _center(self.box)
        since = min(0.6, self.last_t - self.path.t[0])
        then = self.path.at(self.last_t - since)
        if then is None or since < 0.15:
            return (x, y), (0.0, 0.0)
        x0, y0 = _center(then)
        # What comes nearer also seems to move faster.
        growth = math.log(_area(self.box) / _area(then)) / 2 / since
        gap *= 1 + 0.5 * gap * min(1.0, max(0.0, growth))
        vx, vy = (x - x0) / since, (y - y0) / since
        return (x + vx * gap, y + vy * gap), (vx, vy)

    def drove(self, t: float, box: Box, colour: "Colour") -> None:
        """Remember where it was. Later plays of a clip only add what was not seen before."""
        if self.times_seen == 1 or not self.path.t[0] < t < self.path.t[-1]:
            self.path.add(t, box, colour)

    def distance(self) -> float:
        """How far it is from where it was first seen, in its own sizes."""
        n = min(3, len(self.path.box) // 2)
        if n == 0:
            return 0.0
        (x0, y0), (x1, y1) = (
            [median(values) for values in zip(*map(_center, part), strict=True)]
            for part in (self.path.box[:n], self.path.box[-n:])
        )
        return math.hypot(x1 - x0, y1 - y0) / math.sqrt(median(map(_area, self.path.box)))

    def strays(self, t: float, box: Box) -> bool:
        """In a clip that plays again, it must be where it was at this moment before."""
        if self.times_seen == 1:
            return False
        then = self.path.at(t, 1.0)
        if then is None:
            return True
        if not self.path.t[0] <= t <= self.path.t[-1]:
            return False
        (x, y), (ox, oy) = _center(box), _center(then)
        return math.hypot(x - ox, y - oy) > 0.6 * math.sqrt(max(_area(box), _area(then)))

    @property
    def kind(self) -> str:
        return max(self.kinds, key=lambda k: self.kinds[k])

    def category(self) -> tuple[VehicleType, float] | None:
        """The category and its share of the evidence. None when it is not a vehicle."""
        if self.kind == "bike":
            share = self.kinds["bike"] / sum(self.kinds.values())
            best = sorted(self.bike_scores)[-3:]
            return VehicleType.TWO_WHEELER, round(share * sum(best) / len(best), 3)
        if not self.types:
            fallback = VehicleType.CAR if self.kind == "car" else VehicleType.HTV
            return fallback, 0.5
        total = sum(self.types.values())
        best = max(self.types, key=lambda k: self.types[k])
        if best == NOT_A_VEHICLE:
            return None
        return VehicleType(best), round(self.types[best] / total, 3)

    @property
    def side(self) -> Side | None:
        """The side it was seen on most. The sides touch, so a single picture can be wrong."""
        names = [side.side_id for side in self.on]
        if not names:
            return None
        most = max(dict.fromkeys(names), key=names.count)
        return next(side for side in reversed(self.on) if side.side_id == most)

    def trim(self) -> None:
        """Forget what later plays of a clip have made superfluous."""
        del self.on[: -self.RECENT]
        self.bike_scores = sorted(self.bike_scores)[-3:]
        for loop in sorted(self.whole)[: -self.PLAYS]:
            del self.whole[loop]
        self.plate.trim()

    def wrong_way(self) -> bool:
        """Moved clearly against the normal direction of its side of the road.

        Each play of a clip is judged alone and most of them must agree. In one play another
        vehicle can be taken for this one, and their places together would look like a movement.
        """
        side = self.side
        if side is None or side.direction == "any":
            return False
        found = [_against(path, side.direction) for path in self.whole.values()]
        return found.count(True) > found.count(False)

    def notes(self, plate: PlateResult, readable_width: int) -> list[str]:
        """Why the result is incomplete, in words the operator can act on."""
        out = []
        if self.shot and self.shot.cut_off:
            out.append("Partly out of frame")
        if self.hidden_hits > self.hits * 0.5:
            out.append("Partly hidden behind another vehicle")
        if plate.status is PlateStatus.UNCLEAR:
            widest = self.plate_shot.read.read.width if self.plate_shot else 0
            widest = max(widest, self.plate.widest)
            if not self.plate.found:
                out.append("Plate not seen clearly")
            elif widest < readable_width:
                out.append("Plate too small to be sure")
            else:
                out.append("Plate blurred or dirty")
        return out


@dataclass(frozen=True)
class Change:
    vehicle: Vehicle
    vehicle_type: VehicleType
    type_confidence: float
    plate: PlateResult
    new: bool
    new_pictures: bool
    final: bool
    wrong_way: bool
    notes: list[str]
    shot: VehicleShot
    plate_shot: PlateShot | None
    times_seen: int


def nearer_boxes(detection: Detection, others: list[Detection], image: Image) -> list[Box]:
    """Vehicles in front of this one, as places in its picture. A plate there is not its own."""
    x1, y1, x2, y2 = detection.box
    # The picture is a little larger than the box.
    dx, dy = (image.shape[1] - (x2 - x1)) // 2 - x1, (image.shape[0] - (y2 - y1)) // 2 - y1
    return [
        (o.box[0] + dx, o.box[1] + dy, o.box[2] + dx, o.box[3] + dy)
        for o in others
        if o.box[3] > y2 + 4 and covered(o.box, detection.box) > 0
    ]


def _center(box: tuple[float, ...]) -> tuple[float, float]:
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def _area(box: tuple[float, ...]) -> float:
    return max(1.0, (box[2] - box[0]) * (box[3] - box[1]))


def _nothing() -> None:
    """The answer of a check that failed."""


def _other_colour(a: Vehicle, colour: "Colour", known: "Colour" = None) -> bool:
    """Clearly another colour, such as red and white. Shade and distance change it a little."""
    known = known or a.colour
    usual = a.path.usual_colour()
    if not known or not usual or not colour:
        return False
    apart = (math.dist(known, colour) + math.dist(usual, colour)) / 2
    return apart > (60 if a.kind == "bike" else 85)


def inside(zone: Zone, x: float, y: float) -> bool:
    hit, j = False, len(zone) - 1
    for i in range(len(zone)):
        (xi, yi), (xj, yj) = zone[i], zone[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            hit = not hit
        j = i
    return hit


Colour = tuple[float, float, float] | None
Work = Callable[[], None]


class EventManager:
    """Not safe to share between threads.

    Reading plates and categories is slow. Given `background`, that work is handed over to it
    and its answers are taken in on a later frame, so the tracking never waits.
    """

    def __init__(
        self,
        plates: PlateReader,
        types: TypeScorer,
        sides: list[Side] | None = None,
        rules: EventRules | None = None,
        *,
        road: RoadFinder | None = None,
        looped: bool = False,
        background: Callable[[Work], object] | None = None,
    ) -> None:
        self._plates = plates
        self._types = types
        self.sides = sides or []
        self.road = road
        self._looped = looped
        self._background = background
        self._answers: SimpleQueue[Work] = SimpleQueue()
        self._running = 0
        self.rules = rules or EventRules()
        self._tracker = Tracker()
        self._by_track: dict[int, Vehicle] = {}
        self._followed: set[int] = set()
        """Vehicles that a track already follows in this frame, by id()."""
        self._open: list[Vehicle] = []
        self.earlier: list[Vehicle] = []
        """Vehicles of the clip's earlier plays."""
        self._loop = 0
        self._counted: set[str] = set()

    @property
    def counted(self) -> int:
        """The vehicles that passed since this manager was made."""
        return len(self._counted)

    def recall(self, earlier: list[Vehicle]) -> None:
        """Go on from an earlier run of the same clip, so that its vehicles keep their records."""
        self.earlier = earlier
        self._loop = max((v.loop for v in earlier), default=-1) + 1

    def update(
        self, frame: Image, at: datetime, t: float, detections: list[Detection]
    ) -> list[Change]:
        """t is seconds on the source's clock."""
        self._take_answers()
        seen: list[tuple[Vehicle, Detection]] = []
        tracks = self._tracker.update(detections, t)
        if self.road:
            clear = [(i, None if d.hidden else d.box, d.kind == "bike") for i, d in tracks]
            self.road.see(clear, frame.shape[1], frame.shape[0])
        # Vehicles that a track already follows in this frame. A new track is not one of them.
        self._followed = {id(v) for i, _ in tracks if (v := self._by_track.get(i))}
        for track_id, detection in tracks:
            vehicle = self._vehicle_for(track_id, detection, at, t)
            vehicle = self._observe(vehicle, detection, frame, at, t)
            seen.append((vehicle, detection))
        self._look_at_types(frame, seen)
        self._look_at_plates(frame, t, seen)
        changes = [c for vehicle in self._open if (c := self._change(vehicle))]
        return changes + self._close(
            lambda v: t - v.last_t > self.rules.lost_after_s and not v.busy
        )

    def visible(self, t: float) -> list[Vehicle]:
        """The watched vehicles in the frame at time t. Those without `sent` are not counted yet."""
        return [v for v in self._open if v.last_t == t and (v.sent or v.hits > 2)]

    def finish(self) -> list[Change]:
        """Close every open event, when the source ends."""
        while self._running:
            self._answers.get()()
        # What is still in the picture gets no chance to come nearer.
        now = max((v.last_t for v in self._open), default=0.0)
        for v in self._open:
            if now - v.last_t < 0.5 and v.last_t - v.path.t[0] >= self.rules.far_seconds:
                v.near = True
        return self._close(lambda _: True)

    def next_loop(self) -> list[Change]:
        """The same clip starts again: the same moment shows the same vehicle."""
        changes = self.finish()
        self._loop += 1
        self._tracker = Tracker()
        if self.road:
            self.road.restart()
        return changes

    def _ask(self, vehicle: Vehicle, work: Callable[[], Work]) -> None:
        """Run slow work now or in the background. It returns what to do with its answer."""
        if self._background is None:
            work()()
            return
        vehicle.busy = True
        self._running += 1

        def job() -> None:
            try:
                answer = work()
            except Exception:
                log.exception("a plate or category check failed")
                answer = _nothing

            def take() -> None:
                self._running -= 1
                vehicle.busy = False
                answer()

            self._answers.put(take)

        self._background(job)

    def _take_answers(self) -> None:
        while True:
            try:
                self._answers.get_nowait()()
            except Empty:
                return

    def _vehicle_for(self, track_id: int, detection: Detection, at: datetime, t: float) -> Vehicle:
        vehicle = self._by_track.get(track_id)
        if vehicle and vehicle.strays(t, detection.box):
            vehicle = None  # The track went over to a neighbour.
        if vehicle is None or vehicle.last_t == t:
            colour = None if detection.hidden else detection.colour
            vehicle = self._recover(t, detection.box, colour, detection.kind == "bike")
        if vehicle is None:
            vehicle = Vehicle(at, at, -math.inf, detection.box, PlateVote(self.rules.plates))
            vehicle.loop = self._loop
            self._open.append(vehicle)
        self._by_track[track_id] = vehicle
        return vehicle

    def _recover(self, start: float, box: Box, colour: Colour, bike: bool) -> Vehicle | None:
        """The vehicle that was lost shortly before `start` and goes on at `box`.

        Uses position, movement, size and colour. Plates are not used: two vehicles can carry
        the same one.
        """
        x, y = _center(box)
        best: tuple[float, Vehicle] | None = None
        for vehicle in self._open:
            gap = start - vehicle.last_t
            # The tracker may see the old and the new box together for a moment.
            if not -0.2 < gap <= self.rules.lost_after_s or id(vehicle) in self._followed:
                continue
            if (vehicle.kind == "bike") != bike or _other_colour(vehicle, colour):
                continue
            if vehicle.strays(start, box):
                continue
            gap = max(gap, 0.0)
            if not 0.35 < _area(box) / _area(vehicle.box) < 3 + 3 * gap:
                continue
            (px, py), (vx, vy) = vehicle.expected(gap)
            size = math.sqrt(max(_area(vehicle.box), _area(box)))
            dx, dy, speed = (x - px) / size, (y - py) / size, math.hypot(vx, vy)
            if speed * gap < 0.3 * size:
                distance = math.hypot(dx, dy)
                fits = distance < 0.6
            else:
                # Its direction is well known, how fast it comes nearer is not.
                along = (dx * vx + dy * vy) / speed
                across = abs(dx * vy - dy * vx) / speed
                distance = across + 0.5 * abs(along)
                fits = across < 0.5 and -0.6 - 0.3 * gap < along < 0.6 + 1.5 * gap
            if fits and (best is None or distance < best[0]):
                best = distance, vehicle
        return best[1] if best else None

    def _from_earlier_loop(self, vehicle: Vehicle) -> Vehicle | None:
        """The vehicle that was at this place at this moment when the clip played before."""
        t, box = vehicle.last_t, vehicle.box
        x, y = _center(box)
        # One already found in this play counts too: the tracker may have lost it for a moment.
        found = [
            v
            for v in self._open
            if v.times_seen > 1 and v.last_t < t and id(v) not in self._followed
        ]
        near: list[tuple[float, int]] = []
        olds = [*self.earlier, *found]
        for i, old in enumerate(olds):
            then = old.path.at(t, 0.3)
            if then is None or (old.kind == "bike") != (vehicle.kind == "bike"):
                continue
            before, now = old.path.colour_at(t), vehicle.path.colour_at(t)
            if before and now and math.dist(before, now) > 60:
                continue  # At the same moment of the clip it must look the same.
            if _other_colour(old, vehicle.colour, old.path.colour_at(t, 2.0)):
                continue
            ratio = _area(box) / _area(then)
            if not 0.5 < ratio < 2:
                continue
            ox, oy = _center(then)
            distance = math.hypot(x - ox, y - oy) / math.sqrt(_area(box))
            if distance < 0.45:
                near.append((distance + 0.3 * abs(math.log(ratio)) + 0.2 * (old in found), i))
        near.sort()
        if not near:
            return None
        # Two vehicles close together: wait for a clearer moment, unless it must be counted now.
        unclear = len(near) > 1 and near[1][0] < near[0][0] * 1.5 + 0.1
        if unclear and vehicle.hits < self.rules.min_hits:
            return None
        return olds[near[0][1]]

    def _observe(
        self, vehicle: Vehicle, detection: Detection, frame: Image, at: datetime, t: float
    ) -> Vehicle:
        gap = t - vehicle.last_t
        if vehicle.hits and 0 < gap < math.inf:
            vehicle.evidence += detection.confidence * min(gap, 0.25)
        vehicle.box, vehicle.last_t, vehicle.last_seen_at = detection.box, t, at
        if detection.hidden:
            vehicle.hidden_hits += 1
        else:
            vehicle.colour = detection.colour
        vehicle.hits += 1
        vehicle.drove(t, detection.box, None if detection.hidden else detection.colour)
        vehicle.kinds[detection.kind] += detection.confidence
        if detection.kind == "bike":
            vehicle.bike_scores.append(detection.confidence)

        if vehicle.sent is None and vehicle.times_seen == 1 and 1 < vehicle.hits <= 8:
            # Its first moments may have looked like a second vehicle next to the first.
            start, first = vehicle.path.t[0], vehicle.path.box[0]
            old = self._recover(start, first, vehicle.colour, vehicle.kind == "bike")
            if old is not None and old is not vehicle and old.path.t[0] < start:
                vehicle = self._continue(old, vehicle)

        if vehicle.loop == self._loop and vehicle.sent is None and self.earlier:
            old = self._from_earlier_loop(vehicle)
            if old is not None:
                vehicle = self._continue(old, vehicle)

        height, width = frame.shape[:2]
        x = (detection.box[0] + detection.box[2]) / 2 / width
        # The wheels, not the middle of the vehicle, say where it is on the road.
        y = (detection.box[3] - 0.02 * height) / height
        if (detection.box[3] - detection.box[1]) / height >= self._near_height(vehicle):
            vehicle.near = True
        side = next((s for s in self.sides if inside(s.zone, x, y)), None)
        if side:
            vehicle.on.append(side)
        if not vehicle.driving:
            vehicle.driving = vehicle.distance() > self.rules.driven
        outside = cut_off(frame, detection.box)
        if not outside:
            vehicle.whole[self._loop].add(t, detection.box)
        score = clarity(frame, detection.box, detection.confidence)
        if vehicle.shot is None or score > vehicle.shot.score:
            vehicle.shot = VehicleShot(frame, detection.box, score, outside)
        return vehicle

    def _near_height(self, vehicle: Vehicle) -> float:
        bike = vehicle.kind == "bike"
        usual = self.rules.near_bike_height if bike else self.rules.near_height
        # A camera high above the road sees every vehicle small.
        seen = self.road.usual_height(bike) if self.road else None
        return min(usual, 0.33 * seen) if seen else usual

    def _continue(self, old: Vehicle, new: Vehicle) -> Vehicle:
        """Carry on an event from an earlier play of the clip."""
        if old in self.earlier:
            self.earlier.remove(old)
            self._open[self._open.index(new)] = old
        else:
            self._open.remove(new)
        for track, vehicle in self._by_track.items():
            if vehicle is new:
                self._by_track[track] = old
        if old.event_id not in self._counted:
            old.started_at = new.started_at  # The first time in this run.
        if old.loop != self._loop:
            old.loop, old.times_seen = self._loop, old.times_seen + 1
        old.box, old.last_t, old.last_seen_at = new.box, new.last_t, new.last_seen_at
        old.hits += new.hits
        old.on += new.on
        old.evidence += new.evidence
        old.last_look_t = -math.inf
        old.hidden_hits += new.hidden_hits
        old.bike_scores += new.bike_scores
        old.plate.absorb(new.plate)
        for moment in zip(new.path.t, new.path.box, new.path.colour, strict=True):
            old.drove(*moment)
        for loop, path in new.whole.items():
            for t, box in zip(path.t, path.box, strict=True):
                old.whole[loop].add(t, box)
        for kind, value in new.kinds.items():
            old.kinds[kind] += value
        old.trim()
        return old

    def _look_at_types(self, frame: Image, seen: list[tuple[Vehicle, Detection]]) -> None:
        """Ask for the category again only when the picture is clearly better."""
        for vehicle, detection in seen:
            if vehicle.kind == "bike" or not vehicle.driving or vehicle.busy:
                continue
            score = vehicle.shot.score if vehicle.shot else 0.0
            if vehicle.type_looks >= self.rules.type_looks and score < vehicle.type_look_score * 2:
                continue
            if score <= vehicle.type_look_score * 1.5:
                continue
            vehicle.type_looks += 1
            vehicle.type_look_score = score
            size = _area(detection.box) / (frame.shape[0] * frame.shape[1])
            self._ask(
                vehicle, partial(self._check_type, vehicle, crop(frame, detection.box, 0.04), size)
            )

    def _check_type(self, vehicle: Vehicle, image: Image, size: float) -> Work:
        scores = self._types.scores(image)

        def answer() -> None:
            for name, share in scores.items():
                vehicle.types[name] += share * size

        return answer

    def _look_at_plates(
        self, frame: Image, t: float, seen: list[tuple[Vehicle, Detection]]
    ) -> None:
        due = [
            (v, d)
            for v, d in seen
            if v.driving
            and not v.busy
            and self._plate_width(v, d) >= self.rules.min_plate_width
            and not v.plate.settled
        ]
        # Near vehicles first, because their plates can be read and they leave soon. Waiting
        # counts too, so that a crowded frame delays the others but skips none.
        due.sort(key=lambda item: -self._plate_width(*item) * min(t - item[0].last_look_t, 2.0))
        free = self.rules.plate_looks_per_frame - self._running
        for vehicle, detection in due[: max(0, free)]:
            vehicle.last_look_t = t
            image = crop(frame, detection.box, pad=0.03)
            nearer = nearer_boxes(detection, [d for _, d in seen], image)
            clear = self._shows_a_plate(vehicle, detection, frame)
            self._ask(vehicle, partial(self._check_plate, vehicle, image, nearer, clear))

    def _shows_a_plate(self, vehicle: Vehicle, detection: Detection, frame: Image) -> bool:
        """Near, whole and not hidden, so that finding no plate means there is none."""
        if detection.hidden or cut_off(frame, detection.box) or vehicle.times_seen > 1:
            return False
        return self._plate_width(vehicle, detection) >= self.rules.readable_width

    def _plate_width(self, vehicle: Vehicle, detection: Detection) -> float:
        """How wide its plate should be in the picture, in pixels."""
        x1, _, x2, _ = detection.box
        share = self.rules.plate_share_bike if vehicle.kind == "bike" else self.rules.plate_share
        return (x2 - x1) * share

    def _check_plate(self, vehicle: Vehicle, image: Image, nearer: list[Box], clear: bool) -> Work:
        read = self._plates.read(image, nearer)
        pictures = vehicle.plate.with_picture(read.picture) if read else ()
        # Nothing new to learn from a picture that is not among the best.
        better = read is not None and any(p is read.picture for p in pictures)
        together = self._plates.read_together(pictures) if better else None

        def answer() -> None:
            if read is None:
                vehicle.plate.saw_no_plate(clear)
                return
            vehicle.plate.saw_plate(read.read)
            vehicle.plate.pictures = vehicle.plate.with_picture(read.picture)
            if together:
                vehicle.plate.saw_together(together)
            score = read.confidence * read.read.width * (0.3 + min(read.read.chars))
            if vehicle.plate_shot is None or score > vehicle.plate_shot.score:
                vehicle.plate_shot = PlateShot(image, read, score)

        return answer

    def _change(self, vehicle: Vehicle, final: bool = False) -> Change | None:
        if not vehicle.driving or not vehicle.near or vehicle.shot is None:
            return None
        if vehicle.hits < self.rules.min_hits or vehicle.evidence < self.rules.min_evidence:
            return None
        if vehicle.kind != "bike" and not vehicle.types and not final:
            return None  # The first category check is still running.
        category = vehicle.category()
        if category is None:
            return None
        vehicle_type, type_confidence = category
        plate = vehicle.plate.result(final or vehicle.times_seen > 1)
        wrong_way = vehicle.wrong_way()
        notes = vehicle.notes(plate, self.rules.readable_width) if final else []
        shot = vehicle.shot.score
        plate_shot = vehicle.plate_shot.score if vehicle.plate_shot else 0.0
        facts = (vehicle_type, plate.status, plate.text, vehicle.times_seen, wrong_way)
        better = (
            shot > vehicle.sent_scores[0] * self.rules.better_shot
            or plate_shot > vehicle.sent_scores[1] * self.rules.better_shot
        )
        new = vehicle.sent is None
        if not new and vehicle.sent == facts and not better and not final:
            return None
        self._counted.add(vehicle.event_id)
        improved = shot > vehicle.sent_scores[0] or plate_shot > vehicle.sent_scores[1]
        pictures = new or better or (final and improved)
        vehicle.sent = facts
        if pictures:
            vehicle.sent_scores = (shot, plate_shot)
        return Change(
            vehicle=vehicle,
            vehicle_type=vehicle_type,
            type_confidence=type_confidence,
            plate=plate,
            new=new,
            new_pictures=pictures,
            final=final,
            wrong_way=wrong_way,
            notes=notes,
            shot=vehicle.shot,
            plate_shot=vehicle.plate_shot,
            times_seen=vehicle.times_seen,
        )

    def _close(self, done: Callable[[Vehicle], bool]) -> list[Change]:
        closed = [v for v in self._open if done(v)]
        if not closed:
            return []
        self._open = [v for v in self._open if v not in closed]
        self._by_track = {k: v for k, v in self._by_track.items() if v not in closed}
        changes = [c for v in closed if (c := self._change(v, final=True))]
        if self._looped:
            for vehicle in closed:
                if vehicle.sent is not None and vehicle.shot is not None:
                    # The picture is saved by now. Keeping every full frame would fill the memory.
                    vehicle.shot = replace(vehicle.shot, frame=NO_IMAGE)
                    self.earlier.append(vehicle)
        return changes
