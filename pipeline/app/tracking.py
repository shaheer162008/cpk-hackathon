"""Follows vehicles from frame to frame.

Works by time instead of by frame, because a busy computer skips frames unevenly. Each vehicle's
box is moved forward to the new frame's time, then matched with what was detected there.
"""

import math
from dataclasses import dataclass, replace

import numpy as np
from scipy.optimize import linear_sum_assignment

from app.images import Box

Floats = tuple[float, float, float, float]


@dataclass(frozen=True)
class Detection:
    kind: str
    """What the detector saw: bike, car, bus or truck. Or a person, who is not on a bike it saw."""
    confidence: float
    box: Box
    colour: tuple[float, float, float] | None = None
    """Mean colour of the middle of the vehicle, to tell neighbours apart."""
    rider: Box | None = None
    """The person on a motorcycle. Easier to find than the motorcycle, and never in two halves."""
    hidden: bool = False
    """Something nearer covers a good part of it, so its box and colour are not to be trusted."""


USUAL_BIKE = (0.44, 1.17, 0.45)
"""A motorcycle from its rider: its top and its wheels below the rider's head, and its width, all
as shares of the rider's height."""


def body(d: Detection) -> Floats | Box:
    """What to follow. For a motorcycle its rider, or the place where the rider should be."""
    if d.kind != "bike":
        return d.box
    if d.rider:
        return d.rider
    top, bottom, _ = USUAL_BIKE
    x1, y1, x2, y2 = d.box
    height = (y2 - y1) / (bottom - top)
    middle, head = (x1 + x2) / 2, y2 - bottom * height
    return middle - 0.25 * height, head, middle + 0.25 * height, head + height


@dataclass(eq=False)
class Track:
    track_id: int
    box: Floats
    """Of the vehicle, or of a motorcycle's rider."""
    t: float
    bike: bool
    hits: int = 1
    colour: tuple[float, float, float] | None = None
    usual_colour: tuple[float, float, float] | None = None
    """Changes slowly, so a moment when something was partly in front does not matter."""
    speed: Floats = (0.0, 0.0, 0.0, 0.0)
    """Movement of each side, in pixels a second."""
    bike_height: float = USUAL_BIKE[1]
    """How far its wheels are below the rider's head, compared with the rider's height."""
    seen: int = 0
    """Times that the motorcycle and its rider were both found."""

    def predict(self, t: float) -> Floats:
        gap = min(t - self.t, 0.8)
        x1, y1, x2, y2 = (side + v * gap for side, v in zip(self.box, self.speed, strict=True))
        return x1, y1, max(x2, x1 + 4), max(y2, y1 + 4)

    def whole(self, d: Detection, t: float) -> Floats | Box:
        """What to follow, at its full size when only a part of the rider can be seen."""
        seen = body(d)
        if d.rider != d.box:
            return seen  # The motorcycle is there too, or nobody is.
        x1, y1, x2, y2 = seen
        p = self.predict(t)
        width, height = self.box[2] - self.box[0], self.box[3] - self.box[1]
        if x2 - x1 < 0.75 * width:
            # The side nearer to where it should be is its own, the other one is covered.
            x1, x2 = (x1, x1 + width) if abs(x1 - p[0]) < abs(x2 - p[2]) else (x2 - width, x2)
        if y2 - y1 < 0.85 * height:
            y2 = y1 + height
        return x1, y1, x2, y2

    def see(self, d: Detection) -> None:
        if d.hidden or d.colour is None:
            return
        self.colour, old = d.colour, self.usual_colour or d.colour
        self.usual_colour = tuple(0.85 * a + 0.15 * b for a, b in zip(old, d.colour, strict=True))  # type: ignore[assignment]

    def other_colour(self, d: Detection) -> float:
        """How different it looks: 0 for the same, about 80 for red and white."""
        if d.hidden or not (d.colour and self.colour and self.usual_colour):
            return 0.0
        return (math.dist(self.colour, d.colour) + math.dist(self.usual_colour, d.colour)) / 2

    def move(self, box: Floats | Box, t: float) -> None:
        gap = t - self.t
        new = tuple((b - a) / gap for a, b in zip(self.box, box, strict=True))
        keep = 0.0 if self.hits == 1 else math.exp(-gap / 0.25)
        self.speed = tuple(keep * a + (1 - keep) * b for a, b in zip(self.speed, new, strict=True))  # type: ignore[assignment]
        self.box, self.t, self.hits = box, t, self.hits + 1


def iou(a: Floats | Box, b: Floats | Box) -> float:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    both = w * h
    return both / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - both)


def covered(a: Floats | Box, b: Floats | Box) -> float:
    """Share of a that lies inside b."""
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return max(0, w) * max(0, h) / ((a[2] - a[0]) * (a[3] - a[1]))


def find_riders(found: list[Detection]) -> list[Detection]:
    """Give each motorcycle the person who sits on it. Other people stay in the list."""
    people = [d.box for d in found if d.kind == "person"]

    def rider(bike: Box) -> Box | None:
        x1, y1, x2, y2 = bike
        width, height = x2 - x1, y2 - y1
        fits = []
        for person in people:
            # Head above the motorcycle, feet not far above the road, and in the middle of it.
            aside = abs((person[0] + person[2]) / 2 - (x1 + x2) / 2) / max(width, 0.4 * height)
            feet = (y2 - person[3]) / height
            tall = (person[3] - person[1]) / height
            if aside < 0.6 and -0.15 < feet < 0.6 and person[1] < y1 and 0.7 < tall < 2.4:
                fits.append((aside + abs(feet - 0.15), person))
        return min(fits)[1] if fits else None

    found = [replace(d, rider=rider(d.box)) if d.kind == "bike" else d for d in found]
    riders = {d.rider for d in found}
    return [d for d in found if d.kind != "person" or d.box not in riders]


def _same_vehicle(a: Detection, b: Detection) -> bool:
    if a.rider and a.rider == b.rider:
        return True
    if iou(a.box, b.box) > 0.55:
        return True
    if (a.kind == "bike") != (b.kind == "bike"):
        return False
    # A box around only a part of the vehicle stands on the same spot of the road. A vehicle
    # further away, hidden behind this one, stands higher up in the picture.
    small, large = sorted((a.box, b.box), key=lambda x: (x[2] - x[0]) * (x[3] - x[1]))
    if a.kind != "bike" and covered(small, large) > 0.95:
        return True  # A car further away would stick out above the roof or at a side.
    height = large[3] - large[1]
    if covered(small, large) > 0.85 and abs(small[1] - large[1]) < 0.1 * height:
        return True  # Its upper part: something hides the wheels.
    return covered(small, large) > 0.5 and abs(large[3] - small[3]) < 0.2 * height


def merge_doubles(found: list[Detection]) -> list[Detection]:
    """Keep one box when the detector gives the same vehicle two, such as car and truck."""
    kept: list[Detection] = []
    for d in sorted(found, key=lambda d: -d.confidence):
        if not any(_same_vehicle(d, k) for k in kept):
            kept.append(d)
    return kept


def mark_hidden(found: list[Detection]) -> list[Detection]:
    def front(d: Detection) -> Floats:
        x1, y1, x2, y2 = d.box
        # The detector's box of a motorcycle leaves out its rider.
        return (x1, y1 - 0.9 * (y2 - y1) if d.kind == "bike" else y1, x2, y2)

    out = []
    for d in found:
        # Lower in the picture means nearer to the camera.
        nearer = [o for o in found if o.box[3] > d.box[3] + 4]
        hidden = any(covered(d.box, front(o)) > 0.25 for o in nearer)
        out.append(replace(d, hidden=hidden))
    return out


class Tracker:
    start_at = 0.3
    """Confidence needed to start following something new. Less is enough to go on."""
    forget_after_s = 1.0

    def __init__(self) -> None:
        self._tracks: list[Track] = []
        self._next = 1

    def update(self, found: list[Detection], t: float) -> list[tuple[int, Detection]]:
        people = [d for d in found if d.kind == "person"]
        found = mark_hidden(merge_doubles([d for d in found if d.kind != "person"]))
        self._tracks = [k for k in self._tracks if t - k.t <= self.forget_after_s]
        out: list[tuple[int, Detection]] = []
        left = set(range(len(found)))
        for i, j in self._match(self._tracks, found, t):
            out.append((self._tracks[i].track_id, self._follow(self._tracks[i], found[j], t)))
            left.discard(j)
        # A motorcycle that something hides is followed by its rider alone.
        lost = [k for k in self._tracks if k.bike and k.t != t and k.hits > 2]
        riders = [Detection("bike", 0.1, p.box, p.colour, p.box) for p in people]
        for i, j in self._match(lost, riders, t):
            out.append((lost[i].track_id, self._follow(lost[i], riders[j], t, alone=True)))
        for j in left:
            d = found[j]
            if d.confidence < self.start_at:
                continue
            box = tuple(map(float, body(d)))
            track = Track(self._next, box, t, d.kind == "bike")  # type: ignore[arg-type]
            track.see(d)
            self._tracks.append(track)
            out.append((self._next, d))
            self._next += 1
        return out

    def _match(
        self, tracks: list[Track], found: list[Detection], t: float
    ) -> list[tuple[int, int]]:
        if not tracks or not found:
            return []
        cost = np.array([[self._cost(k, d, t) for d in found] for k in tracks])
        pairs = zip(*linear_sum_assignment(cost), strict=True)
        return [(int(i), int(j)) for i, j in pairs if cost[i, j] < 1]

    @staticmethod
    def _follow(track: Track, d: Detection, t: float, *, alone: bool = False) -> Detection:
        """Move the track, and return the detection with a trustworthy box."""
        full = track.whole(d, t)
        track.move(full, t)
        track.see(d)
        if not d.rider:
            return d
        x1, y1, x2, y2 = full
        height = y2 - y1
        if not alone:
            # Sometimes the detector's box takes in the motorcycle next to it as well.
            wheels = (d.box[3] - y1) / height
            if track.seen < 3 or abs(wheels - track.bike_height) < 0.25:
                track.seen += 1
                track.bike_height += (wheels - track.bike_height) / min(track.seen, 8)
                return d
        top, bottom, width = USUAL_BIKE
        middle = (x1 + x2) / 2
        box = (
            round(middle - width * height / 2),
            round(y1 + top * height),
            round(middle + width * height / 2),
            round(y1 + max(top + 0.2, track.bike_height if not alone else bottom) * height),
        )
        return replace(d, box=box, hidden=True)

    @staticmethod
    def _cost(track: Track, d: Detection, t: float) -> float:
        """0 for a perfect match, 1 or more when it cannot be the same vehicle."""
        if track.bike != (d.kind == "bike"):
            return 2.0
        p, b = track.predict(t), track.whole(d, t)
        pw, ph, bw, bh = p[2] - p[0], p[3] - p[1], b[2] - b[0], b[3] - b[1]
        ratio = (pw * ph) / (bw * bh)
        # Only the height is compared strictly: a vehicle leaving the picture gets narrower.
        if not 0.33 < ratio < 3 or not 0.55 < ph / bh < 1.8:
            return 2.0
        dx = ((p[0] + p[2]) - (b[0] + b[2])) / 2
        dy = ((p[1] + p[3]) - (b[1] + b[3])) / 2
        distance = math.hypot(dx, dy) / math.sqrt(max(pw * ph, bw * bh))
        # A new track has no known speed yet, so it may be further off.
        reach = 0.9 if track.hits == 1 else 0.6
        if distance >= reach:
            return 2.0
        apart = track.other_colour(d)
        other = min(0.4, apart / 200) if apart > 25 else 0.0
        if track.bike and apart > 25:
            # A rider alone, or one that comes back into view, must also be dressed the same.
            unsure = d.rider == d.box or t - track.t > 0.25
            other = apart / 80 if unsure else min(0.6, apart / 100)
        cost = min(0.99, 0.5 * (1 - iou(p, b)) + 0.5 * distance / reach)
        # Far from where it should be is still possible, but not with another colour as well.
        return cost + other
