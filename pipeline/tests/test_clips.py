"""A clip that is played in a new run goes on with the records it already has."""

from pathlib import Path

from app.clips import ClipMemory, forget
from app.contracts import Camera
from app.events import EventManager
from tests.test_events import AlwaysCar, NoPlates, drive, side

CAMERA = Camera(camera_id="c", name="Main Road", source_kind="video", source_label="a", sides=[])


def play(memory: ClipMemory) -> tuple[EventManager, set[str]]:
    manager = EventManager(NoPlates(), AlwaysCar(), [side()], looped=True)
    manager.recall(memory.load())
    changes = drive(manager, 50, 350) + manager.finish()
    memory.save(manager.earlier)
    return manager, {c.vehicle.event_id for c in changes}


def test_a_new_run_keeps_the_records(tmp_path: Path) -> None:
    clip = tmp_path / "a.mp4"
    clip.write_bytes(b"one")
    memory = ClipMemory(tmp_path / "clips", CAMERA, clip)
    _, first = play(memory)
    manager, second = play(memory)
    assert len(first) == 1 and first == second
    assert manager.counted == 1  # It is shown and counted in the new run too.
    assert manager.earlier[0].times_seen == 2

    clip.write_bytes(b"another video")
    assert ClipMemory(tmp_path / "clips", CAMERA, clip).load() == []
    forget(tmp_path / "clips", "c")
    assert memory.load() == []
