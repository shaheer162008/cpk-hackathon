"""Shapes sent to the website. Mirrored in web/src/lib/types.ts."""

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class VehicleType(StrEnum):
    CAR = "car"
    TWO_WHEELER = "two_wheeler"
    THREE_WHEELER = "three_wheeler"
    HTV = "htv"
    VAN = "van"
    PICKUP = "pickup"
    EMERGENCY = "emergency"


class PlateStatus(StrEnum):
    CHECKING = "checking"
    """Still looking."""
    READ = "read"
    """Several frames agree on the text."""
    UNCLEAR = "unclear"
    """There may be a plate, but the text is not certain."""
    MISSING = "missing"
    """The vehicle was seen well several times and no plate was found."""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PlateResult(_Model):
    status: PlateStatus
    text: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)


class Images(_Model):
    """Paths under /media."""

    frame: str
    vehicle: str
    plate_annotated: str | None = None
    plate: str | None = None


class Details(_Model):
    """Filled in by pipeline 2."""

    status: Literal["pending", "done", "failed"] = "pending"
    make: str | None = None
    model: str | None = None
    colour: str | None = None
    damage: list[str] = []
    decoration: list[str] = []
    pictures: dict[str, str] = {}
    """A close-up of a damage or decoration, by its text. Paths under /media."""
    certainty: Literal["high", "medium", "low"] | None = None
    """The AI's own estimate. It is not a measured score."""
    sample: bool = False
    """True when the values are made up for the demo."""


Direction = Literal["towards", "away", "left_to_right", "right_to_left", "any"]
"""How traffic normally moves, as seen by the camera."""
Point = tuple[float, float]
Zone = list[Point]
"""Corners of an area, from 0 to 1 across the picture."""


class Side(_Model):
    """One side of the road and how traffic moves there. Vehicles are recorded on every side."""

    side_id: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=40)
    direction: Direction = "any"
    zone: Zone = Field(min_length=3, max_length=16)


class CaptureEvent(_Model):
    """One vehicle passing one camera once. The plate is never its identity."""

    event_id: str
    camera_id: str
    camera_name: str
    run_id: str
    side: str | None = None
    first_seen_at: datetime
    last_seen_at: datetime
    vehicle_type: VehicleType
    type_confidence: float = Field(ge=0, le=1)
    plate: PlateResult
    wrong_way: bool = False
    notes: list[str] = []
    """Why the result is incomplete, such as "Partly out of frame"."""
    images: Images
    details: Details = Details()
    times_seen: int = 1
    """More than 1 only for a looped video: the same moment of the clip, played again."""
    delay_ms: int | None = None
    """From the camera frame to the saved record."""
    final: bool = False


class ReportInput(_Model):
    """A vehicle to look for. A plate, or a description of at least two things."""

    plate: str | None = Field(default=None, max_length=16)
    vehicle_type: VehicleType | None = None
    make: str | None = Field(default=None, max_length=40)
    model: str | None = Field(default=None, max_length=40)
    colour: str | None = Field(default=None, max_length=40)
    note: str | None = Field(default=None, max_length=500)
    event_id: str | None = None
    """The recorded vehicle this report was started from, if any."""


class Report(ReportInput):
    report_id: str
    status: Literal["searching", "caught"] = "searching"
    created_at: datetime
    caught_at: datetime | None = None
    sightings: int = 0
    last_seen_at: datetime | None = None
    last_seen_camera: str | None = None


class Alert(_Model):
    alert_id: str
    level: Literal["exact", "possible"]
    status: Literal["open", "confirmed", "dismissed", "past"] = "open"
    """"past" is a sighting that was already recorded when the report was made."""
    created_at: datetime
    handled_at: datetime | None = None
    report: Report
    event: CaptureEvent


class Camera(_Model):
    camera_id: str
    name: str
    source_kind: Literal["video", "rtsp"]
    source_label: str
    """Safe to show: an RTSP address without its login."""
    sides: list[Side] = []
    """Empty means the whole picture."""
    road_auto: bool = True
    """The lines of the road come from where vehicles drive. False once a person changed them."""
    road_vehicles: int = 0
    """How many vehicles the lines come from. 0 means they are still being looked for."""
    reverse: bool = False
    """Play a video backwards. Only for testing wrong-way detection."""
    play_at_login: bool = False
    """Play this video once each time somebody logs in. True for one video at most."""
    is_default: bool = False


class CameraInput(_Model):
    name: str = Field(min_length=1, max_length=60)
    rtsp_url: str = Field(pattern=r"^rtsps?://\S+$", max_length=500)


class CameraUpdate(_Model):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    sides: list[Side] | None = Field(default=None, max_length=6)
    road_auto: bool | None = None
    """True looks for the lines again. Sending new corners in `sides` turns it off."""
    reverse: bool | None = None
    play_at_login: bool | None = None


ServiceState = Literal["off", "ready", "starting", "running", "error"]
"""`ready` means that it works and has nothing to do."""


class PipelineStatus(_Model):
    state: Literal["idle", "starting", "running", "reconnecting", "error"] = "idle"
    camera_id: str | None = None
    camera_name: str | None = None
    run_id: str | None = None
    once: bool = False
    """The video plays one time and then stops, instead of in a loop."""
    started_at: datetime | None = None
    fps: float = 0
    delay_ms: int = 0
    """From the camera frame to the result on that frame."""
    counted: int = 0
    device: str | None = None
    detail: str | None = None
    detection: ServiceState = "off"
    plates: ServiceState = "off"
    details: ServiceState = "off"
    details_detail: str | None = None
