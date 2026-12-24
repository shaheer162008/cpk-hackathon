from datetime import UTC, datetime, timedelta

import numpy as np

from app.contracts import Side, VehicleType
from app.events import Change, EventManager, Path, Vehicle, _against
from app.tracking import Detection, merge_doubles

START = datetime(2026, 1, 1, tzinfo=UTC)
FRAME = np.random.default_rng(0).integers(0, 255, (540, 960, 3), np.uint8)


class NoPlates:
    def read(self, vehicle: np.ndarray, nearer: object = ()) -> None:
        return None

    def read_together(self, pictures: object) -> None:
        return None


class AlwaysCar:
    def scores(self, vehicle: np.ndarray) -> dict[str, float]:
        return {"car": 0.9, "van": 0.1}


def side(**changes: object) -> Side:
    zone = [(0, 0), (1, 0), (1, 1), (0, 1)]
    return Side.model_validate({"side_id": "a", "name": "A", "zone": zone, **changes})


def drive(
    manager: EventManager, y_from: int, y_to: int, x: int = 300, kind: str = "car"
) -> list[Change]:
    changes = []
    for i in range(16):
        y = y_from + (y_to - y_from) * i // 15
        found = [Detection(kind, 0.8, (x, y, x + 120, y + 100))]
        changes += manager.update(FRAME, START + timedelta(seconds=i / 10), i / 10, found)
    return changes


def test_a_vehicle_is_counted_once() -> None:
    manager = EventManager(NoPlates(), AlwaysCar(), [side()])
    changes = drive(manager, 50, 350) + manager.finish()
    assert manager.counted == 1
    assert sum(c.new for c in changes) == 1
    assert changes[-1].final and changes[-1].vehicle_type is VehicleType.CAR


def test_every_side_is_recorded_with_its_own_direction() -> None:
    left = side(name="Left", direction="towards", zone=[(0, 0), (0.5, 0), (0.5, 1), (0, 1)])
    right = side(name="Right", direction="away", zone=[(0.5, 0), (1, 0), (1, 1), (0.5, 1)])
    wrong = {}
    for x in (180, 660):
        manager = EventManager(NoPlates(), AlwaysCar(), [left, right])
        drive(manager, 50, 350, x)
        [last] = manager.finish()
        assert last.vehicle.side
        wrong[last.vehicle.side.name] = last.wrong_way
    assert wrong == {"Left": False, "Right": True}


def test_a_parked_vehicle_is_not_counted() -> None:
    manager = EventManager(NoPlates(), AlwaysCar(), [side()])
    drive(manager, 200, 210)
    assert manager.finish() == []


def test_wrong_way() -> None:
    right = EventManager(NoPlates(), AlwaysCar(), [side(direction="towards")])
    wrong = EventManager(NoPlates(), AlwaysCar(), [side(direction="towards")])
    drive(right, 50, 350)
    drive(wrong, 350, 50)
    assert not right.finish()[-1].wrong_way
    assert wrong.finish()[-1].wrong_way


def test_a_drifting_camera_is_not_the_wrong_way() -> None:
    path = Path()
    for i in range(40):
        path.add(i / 10, (300 - i, 200, 420 - i, 300))
    assert not _against(path, "left_to_right")


def test_the_side_is_where_it_was_seen_most() -> None:
    far = side(name="Far", direction="away", zone=[(0, 0), (1, 0), (1, 0.4), (0, 0.4)])
    near = side(name="Near", direction="towards", zone=[(0, 0.4), (1, 0.4), (1, 1), (0, 1)])
    manager = EventManager(NoPlates(), AlwaysCar(), [far, near])
    drive(manager, 50, 350)
    [last] = manager.finish()
    assert last.vehicle.side == near
    assert not last.wrong_way


def test_the_next_play_of_a_clip_updates_the_same_event() -> None:
    manager = EventManager(NoPlates(), AlwaysCar(), [side()], looped=True)
    first = drive(manager, 50, 350) + manager.next_loop()
    second = drive(manager, 50, 350) + manager.finish()
    assert manager.counted == 1
    assert {c.vehicle.event_id for c in first + second} == {first[0].vehicle.event_id}
    assert second[-1].times_seen == 2


def test_two_boxes_on_one_vehicle_become_one() -> None:
    car = Detection("car", 0.8, (100, 100, 300, 250))
    truck = Detection("truck", 0.4, (105, 95, 305, 250))
    wheel = Detection("bike", 0.3, (500, 200, 530, 300))
    bike = Detection("bike", 0.7, (490, 150, 560, 302))
    behind = Detection("bike", 0.6, (495, 120, 545, 230))
    assert merge_doubles([car, truck, wheel, bike, behind]) == [car, bike, behind]


def test_a_clip_that_plays_often_does_not_add_up() -> None:
    near, far = side(side_id="near"), side(side_id="far", name="Far")
    manager = EventManager(NoPlates(), AlwaysCar(), [near])
    drive(manager, 50, 350)
    vehicle = manager.finish()[-1].vehicle
    vehicle.on = [far] * 400 + [near] * 250 + [far] * 50
    vehicle.whole = {loop: Path() for loop in range(40)}
    assert vehicle.side == far
    vehicle.trim()
    assert vehicle.side == near  # Only the latest pictures decide.
    assert len(vehicle.on) == Vehicle.RECENT
    assert list(vehicle.whole) == list(range(40 - Vehicle.PLAYS, 40))
