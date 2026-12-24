"""The cameras every new database starts with: the test clip, and a clearer one if it is there."""

from pathlib import Path

from app.contracts import Camera, Side

DEFAULT_CAMERA = "default-video"
# The road in pakistan-road-01.mp4, as found by app/road.py from 31 vehicles of that clip. Every
# other camera finds its own. The far side is drawn by hand, because trees hide it.
DEFAULT_ROAD_VEHICLES = 31
DEFAULT_SIDES = [
    Side(
        side_id="near",
        name="Near side",
        direction="towards",
        zone=[
            (1.0, 0.411),
            (0.906, 0.383),
            (0.691, 0.439),
            (0.581, 0.523),
            (0.361, 0.542),
            (0.262, 0.645),
            (0.068, 0.71),
            (0.016, 0.972),
            (0.618, 1.0),
            (0.738, 0.813),
            (0.885, 0.794),
            (1.0, 0.626),
        ],
    ),
    Side(
        side_id="far",
        name="Far side",
        direction="left_to_right",
        zone=[(0, 0.36), (0.62, 0.36), (0.6, 0.44), (0.45, 0.5), (0.2, 0.59), (0, 0.65)],
    ),
]
CLEAR_CAMERA = "clear-video"
# Drawn by hand: the clip is too short for the system to find both roads before it ends.
CLEAR_SIDES = [
    Side(
        side_id="near",
        name="Near side",
        direction="towards",
        zone=[
            (0.37, 0.26),
            (0.66, 0.26),
            (0.8, 0.42),
            (1.0, 0.72),
            (1.0, 1.0),
            (0.13, 1.0),
            (0.33, 0.35),
        ],
    ),
    Side(
        side_id="far",
        name="Far side",
        direction="away",
        zone=[(0, 0.2), (0.3, 0.25), (0.36, 0.3), (0.2, 0.38), (0, 0.6)],
    ),
]


def default_cameras(video: Path, clear_video: Path) -> list[tuple[Camera, Path]]:
    """Each camera with its video, in the order they play after a login."""
    cameras = [
        (
            Camera(
                camera_id=DEFAULT_CAMERA,
                name="Main Road",
                source_kind="video",
                source_label=video.name,
                sides=DEFAULT_SIDES,
                road_vehicles=DEFAULT_ROAD_VEHICLES,
                play_at_login=True,
                is_default=True,
            ),
            video,
        )
    ]
    if clear_video.is_file():
        clear = Camera(
            camera_id=CLEAR_CAMERA,
            name="UK Road",
            source_kind="video",
            source_label=clear_video.name,
            sides=CLEAR_SIDES,
            road_auto=False,
            play_at_login=True,
            is_default=True,
        )
        cameras.append((clear, clear_video))
    return cameras
