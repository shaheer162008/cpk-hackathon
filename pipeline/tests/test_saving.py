"""Records are saved in the right order, also when saving is slower than the traffic."""

import threading
from types import SimpleNamespace
from typing import Any

import numpy as np

from app.contracts import PlateResult, PlateStatus, VehicleType
from app.events import Change
from app.saving import SavingQueue


def change(name: str, **facts: Any) -> Change:
    shot: Any = SimpleNamespace(frame=np.ones(facts.pop("picture", 4)))
    vehicle: Any = SimpleNamespace(event_id=name)
    usual: dict[str, Any] = {
        "vehicle_type": VehicleType.CAR,
        "type_confidence": 0.5,
        "plate": PlateResult(status=PlateStatus.UNCLEAR),
        "new": False,
        "new_pictures": False,
        "final": False,
        "wrong_way": False,
        "notes": [],
        "plate_shot": None,
        "times_seen": 1,
    }
    return Change(vehicle=vehicle, shot=shot, **(usual | facts))


def test_new_vehicles_first_and_only_the_latest_state() -> None:
    saved: list[tuple[Change, float | None]] = []
    busy, go = threading.Event(), threading.Event()

    def save(done: Change, clock: float | None) -> None:
        saved.append((done, clock))
        busy.set()
        go.wait(5)

    with SavingQueue(save) as queue:
        queue.add(change("first", new=True), 1.0)
        assert busy.wait(5)
        queue.add(change("old"), 2.0)
        queue.add(change("late", new=True), 3.0)
        queue.add(change("late", type_confidence=0.9, final=True, picture=0), 4.0)
        go.set()
    assert [(c.vehicle.event_id, clock) for c, clock in saved] == [
        ("first", 1.0),
        ("late", 3.0),
        ("old", 2.0),
    ]
    late = saved[1][0]
    assert late.new and late.final and late.type_confidence == 0.9
    assert late.shot.frame.size == 4
