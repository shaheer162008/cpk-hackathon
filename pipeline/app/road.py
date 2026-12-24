"""Finds the road by itself, from where vehicles really drive.

Nobody has to draw lines for a new camera. Every vehicle leaves a path of wheel positions. Paths
in one direction form one side of the road, and paths in the other direction form the other.
"""

import math
from dataclasses import dataclass, field

import cv2
import numpy as np

from app.contracts import Direction, Side, Zone
from app.images import Box

COLUMNS, ROWS = 192, 108
FIRST_ANSWER = 12
"""Vehicles that must have driven along the road before its lines are trusted."""
ENOUGH = 250
"""After this many, more vehicles no longer change the lines."""
MARGIN = 0.018
"""Space added around the paths, as a share of the picture's width."""
MAX_POINTS = 14


@dataclass
class _Path:
    feet: list[tuple[float, float]] = field(default_factory=list)
    """Where the wheels were, from 0 to 1 across the picture."""
    widths: list[float] = field(default_factory=list)
    sizes: list[float] = field(default_factory=list)
    """Box heights, only while the whole vehicle was in the picture."""
    bike: bool = False

    def movement(self) -> tuple[float, float]:
        """From the first few positions to the last few, so one bad box changes little."""
        n = min(3, len(self.feet) // 2)
        start, end = np.mean(self.feet[:n], 0), np.mean(self.feet[-n:], 0)
        return float(end[0] - start[0]), float(end[1] - start[1])

    def clear(self) -> bool:
        """Moved well over its own width in a steady line. Parked and flickering boxes did not."""
        if len(self.feet) < 5:
            return False
        moved = math.hypot(*self.movement())
        steps = np.diff(np.array(self.feet), axis=0)
        travelled = float(np.hypot(steps[:, 0], steps[:, 1]).sum())
        return moved > 1.2 * float(np.median(self.widths)) and moved > 0.6 * travelled

    def growth(self) -> float:
        if len(self.sizes) < 2:
            return 1.0
        n = max(1, len(self.sizes) // 4)
        return float(np.median(self.sizes[-n:]) / np.median(self.sizes[:n]))


class RoadFinder:
    def __init__(self, known: int = 0) -> None:
        self._paths: dict[int, _Path] = {}
        self._done: list[_Path] = []
        self._used = known
        """Vehicles behind the lines that are in use now. 0 starts from nothing."""
        self._complete = False

    def see(self, tracks: list[tuple[int, Box | None, bool]], width: int, height: int) -> None:
        """All tracked vehicles of one frame, on every part of the picture.

        A box of None is a vehicle whose wheels are hidden, so its place is not known. The last
        value says whether it is a motorcycle.
        """
        for track, box, bike in tracks:
            path = self._paths.setdefault(track, _Path(bike=bike))
            if box is None:
                continue
            x1, y1, x2, y2 = box
            if x1 > 2 and x2 < width - 3 and y2 < height - 3:
                path.sizes.append((y2 - y1) / height)
            path.feet.append(((x1 + x2) / 2 / width, min(y2 / height, 1.0)))
            path.widths.append((x2 - x1) / width)
        here = {track for track, _, _ in tracks}
        for track in [t for t in self._paths if t not in here]:
            # A track that comes back later simply gives a second, shorter path.
            path = self._paths.pop(track)
            if path.clear() and not self._complete and len(self._done) < ENOUGH:
                self._done.append(path)

    def usual_height(self, bike: bool) -> float | None:
        """How large vehicles get on this camera, as a share of the picture's height."""
        tallest = [max(p.sizes) for p in self._done if p.bike == bike and p.sizes]
        return float(np.median(tallest)) if len(tallest) >= 8 else None

    def restart(self) -> None:
        """The clip starts again, so no vehicle continues."""
        self.see([], 1, 1)
        if len(self._done) >= FIRST_ANSWER:
            self._complete = True  # Another play shows the same vehicles again.
        else:
            self._done.clear()

    def find(self, old: list[Side]) -> tuple[list[Side], int] | None:
        """New lines and how many vehicles they come from, when there is clearly more to go by."""
        seen = len(self._done)
        if seen < max(FIRST_ANSWER, self._used * 1.3):
            return None
        sides = _sides(self._done, old, keep=self._used > 0)
        if not sides:
            return None
        self._used = seen
        return sides, seen


def _sides(paths: list[_Path], old: list[Side], keep: bool) -> list[Side]:
    """With `keep`, ground that was already found stays part of the road."""
    groups = _by_direction(paths)
    if not groups:
        return []
    groups.sort(key=lambda g: -np.median([np.median(p.widths) for p in g]))
    ground = [_ground(g) for g in groups]
    names = [("near", "Near side"), ("far", "Far side")] if len(groups) > 1 else [("road", "Road")]
    if len(groups) == 1 and (same := _side_under(ground[0][0], old)):
        names = [(same.side_id, same.name)]  # Only one side had traffic this time.
    before = {s.side_id: s for s in old}
    out = []
    for i, (side_id, name) in enumerate(names):
        paths_here, nearest = ground[i]
        # One path alone may come from a bad box, so two vehicles must agree.
        area = paths_here >= 2
        if len(ground) > 1:
            area &= nearest < ground[1 - i][1]
        known = before.pop(side_id, None)
        if keep and known:
            area |= _filled(known.zone)
        zone = _outline(area)
        if zone is None:
            if side_id != "far":
                return []
            continue
        out.append(
            Side(
                side_id=side_id,
                name=known.name if known else name,
                direction=known.direction if known else _direction(groups[i]),
                zone=zone,
            )
        )
    # A side with too few clear paths this time keeps its old lines.
    return [*out, *before.values()] if keep else out


def _by_direction(paths: list[_Path]) -> list[list[_Path]]:
    """The traffic one way, and the traffic the other way when there is any."""
    # Longer paths say more about the direction of the road.
    moves = np.array([p.movement() for p in paths]) * [16 / 9, 1]
    axis = np.linalg.eigh(moves.T @ moves)[1][:, -1]
    ways = moves / np.hypot(moves[:, 0], moves[:, 1])[:, None]
    along = ways @ axis
    # A few odd paths are not a side of the road.
    enough = max(3, 0.08 * len(paths))

    def chosen(here: np.ndarray) -> list[_Path]:
        return [p for p, yes in zip(paths, here, strict=True) if yes]

    groups = [g for g in (chosen(along > 0.5), chosen(along < -0.5)) if len(g) >= enough]
    if len(groups) == 1:
        # From a bridge both sides can cross the picture the same way: one comes nearer while the
        # other drives away.
        growth = np.array([p.growth() for p in paths])
        nearer, away = growth > 1.15, growth < 0.87
        if min(nearer.sum(), away.sum()) >= enough:
            one, other = ways[nearer].mean(0), ways[away].mean(0)
            if one @ other < 0.7 * np.linalg.norm(one) * np.linalg.norm(other):
                return [chosen(nearer), chosen(away)]
    return groups


def _side_under(paths: np.ndarray, sides: list[Side]) -> Side | None:
    """The known side that most of these paths run on."""
    driven = paths >= 2
    shares = [(float((driven & _filled(s.zone)).sum()) / max(1, driven.sum()), s) for s in sides]
    best = max(shares, key=lambda s: s[0], default=None)
    return best[1] if best and best[0] > 0.3 else None


def _filled(zone: Zone) -> np.ndarray:
    mask = np.zeros((ROWS, COLUMNS), np.uint8)
    corners = np.array(zone) * [COLUMNS - 1, ROWS - 1]
    cv2.fillPoly(mask, [corners.round().astype(np.int32)], 1)
    return mask.astype(bool)


def _ground(paths: list[_Path]) -> tuple[np.ndarray, np.ndarray]:
    """For each cell of the picture: how many vehicles drove there, and how far the nearest was."""
    count = np.zeros((ROWS, COLUMNS), np.int32)
    nearest = np.full((ROWS, COLUMNS), np.inf, np.float32)
    for path in paths:
        driven = np.full((ROWS, COLUMNS), 255, np.uint8)
        points = [(round(x * (COLUMNS - 1)), round(y * (ROWS - 1))) for x, y in path.feet]
        wide = max(1, round(float(np.median(path.widths)) * COLUMNS * 0.25))
        cv2.polylines(driven, [np.array(points, np.int32)], False, 0, wide)
        away = cv2.distanceTransform(driven, cv2.DIST_L2, 5)
        count += away <= MARGIN * COLUMNS
        nearest = np.minimum(nearest, away)
    return count, nearest


def _outline(area: np.ndarray) -> Zone | None:
    mask = area.astype(np.uint8)
    # Close the gaps between lanes. The border keeps the closing from eating the picture's edge.
    big = cv2.copyMakeBorder(mask, 40, 40, 40, 40, cv2.BORDER_REPLICATE)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31))
    mask = cv2.morphologyEx(big, cv2.MORPH_CLOSE, kernel)[40:-40, 40:-40]
    shapes, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not shapes:
        return None
    shape = max(shapes, key=cv2.contourArea)
    if cv2.contourArea(shape) < 0.01 * ROWS * COLUMNS:
        return None
    step = 1.0
    while len(corners := cv2.approxPolyDP(shape, step, True)) > MAX_POINTS:
        step += 0.25
    if len(corners) < 3:
        return None
    return [
        (round(int(x) / (COLUMNS - 1), 3), round(int(y) / (ROWS - 1), 3)) for x, y in corners[:, 0]
    ]


def _direction(paths: list[_Path]) -> Direction:
    across, down = np.median([p.movement() for p in paths], axis=0) * [16 / 9, 1]
    growth = float(np.median([p.growth() for p in paths]))
    # Whatever moves mostly across the picture is judged by that, the larger and surer movement.
    if abs(across) < 3.5 * abs(down):
        if growth > 1.25:
            return "towards"
        if growth < 0.8:
            return "away"
    return "left_to_right" if across > 0 else "right_to_left"
