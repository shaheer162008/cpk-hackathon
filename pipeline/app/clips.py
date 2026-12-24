"""Remembers the vehicles of a clip between runs.

A clip that is played again shows the same vehicles. Without this, every run would record them
once more and ask Gemini about each of them again.
"""

import logging
import pickle
from dataclasses import fields
from pathlib import Path

from app.contracts import Camera
from app.events import Path as VehiclePath
from app.events import Vehicle
from app.images import PlateRead, PlateShot, VehicleShot
from app.plates import PlateVote, Read

log = logging.getLogger("pipeline")

FORMAT = [
    (kind.__name__, [f.name for f in fields(kind)])
    for kind in (Vehicle, VehiclePath, VehicleShot, PlateShot, PlateRead, PlateVote, Read)
]
"""What a vehicle consists of. A file written before a change to these is not used any more."""


class ClipMemory:
    """One file for each clip and direction, written and read only by this service."""

    def __init__(self, folder: Path, camera: Camera, clip: Path) -> None:
        way = "reversed" if camera.reverse else "forward"
        self._file = folder / f"{camera.camera_id}.{way}.pickle"
        # Another video under the same name shows other vehicles.
        self._key = (FORMAT, clip.stat().st_size)

    def load(self) -> list[Vehicle]:
        try:
            key, vehicles = pickle.loads(self._file.read_bytes())
        except FileNotFoundError:
            return []
        except Exception:
            log.warning("the memory of a clip could not be read, so it starts again")
            return []
        return vehicles if key == self._key else []

    def save(self, vehicles: list[Vehicle]) -> None:
        try:
            self._file.parent.mkdir(parents=True, exist_ok=True)
            unfinished = self._file.with_suffix(".part")
            unfinished.write_bytes(pickle.dumps((self._key, vehicles)))
            unfinished.replace(self._file)
        except OSError:
            log.exception("the memory of a clip could not be saved")


def forget(folder: Path, camera_id: str) -> None:
    for file in folder.glob(f"{camera_id}.*"):
        file.unlink(missing_ok=True)
