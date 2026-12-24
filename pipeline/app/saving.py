"""Saves changed vehicles beside the live picture, without falling behind when many arrive."""

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from types import TracebackType

from app.events import Change

Save = Callable[[Change, float | None], None]
"""Gets the change, and when its camera picture was taken."""


class SavingQueue:
    """New vehicles go first. Of a vehicle that changes while it waits, only the latest is saved."""

    def __init__(self, save: Save) -> None:
        self._save = save
        self._waiting: dict[str, tuple[Change, float | None]] = {}
        self._lock = threading.Lock()
        self._worker = ThreadPoolExecutor(1, "saving")

    def __enter__(self) -> "SavingQueue":
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self._worker.shutdown()

    def add(self, change: Change, clock: float | None) -> None:
        key = change.vehicle.event_id
        with self._lock:
            earlier = self._waiting.get(key)
            if earlier:
                change, clock = _join(earlier, (change, clock))
            self._waiting[key] = change, clock
        if not earlier:
            self._worker.submit(self._next)

    def _next(self) -> None:
        with self._lock:
            new = (key for key, (change, _) in self._waiting.items() if change.new)
            change, clock = self._waiting.pop(next(new, None) or next(iter(self._waiting)))
        self._save(change, clock)


def _join(
    earlier: tuple[Change, float | None], later: tuple[Change, float | None]
) -> tuple[Change, float | None]:
    before, now = earlier[0], later[0]
    joined = replace(
        now,
        new=before.new or now.new,
        new_pictures=before.new_pictures or now.new_pictures,
        # A vehicle that has left no longer keeps its picture.
        shot=now.shot if now.shot.frame.size else before.shot,
        plate_shot=now.plate_shot or before.plate_shot,
    )
    return joined, earlier[1] if before.new else later[1]
