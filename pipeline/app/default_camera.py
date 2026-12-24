"""The camera every new database starts with: the test clip."""

from app.contracts import Side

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
