from datetime import UTC, datetime
from typing import Any

import pytest

from app.colours import same_colour
from app.contracts import CaptureEvent, Details, Images, PlateResult, PlateStatus, Report
from app.matching import match

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def event(text: str | None, status: str = "read", **details: Any) -> CaptureEvent:
    return CaptureEvent.model_validate(
        {
            "event_id": "e",
            "camera_id": "c",
            "camera_name": "Main Road",
            "run_id": "r",
            "first_seen_at": NOW,
            "last_seen_at": NOW,
            "vehicle_type": "car",
            "type_confidence": 0.9,
            "plate": PlateResult(status=PlateStatus(status), text=text),
            "images": Images(frame="f", vehicle="v"),
            "details": Details(status="done", **details) if details else Details(),
        }
    )


def report(**wanted: Any) -> Report:
    return Report(report_id="p", created_at=NOW, **wanted)


@pytest.mark.parametrize(
    ("wanted", "seen", "status", "level"),
    [
        ("T-3855", "T3855", "read", "exact"),
        ("t 3855", "T3855", "unclear", "possible"),
        ("BMN 694", "BMW694", "unclear", "possible"),
        ("T3855", "CBB313", "read", None),
        ("T3855", None, "missing", None),
    ],
)
def test_plate(wanted: str, seen: str | None, status: str, level: str | None) -> None:
    assert match(report(plate=wanted), event(seen, status)) == level


def test_description_is_never_certain() -> None:
    red = event(None, "missing", make="Suzuki", colour="dark red")
    assert match(report(colour="red", vehicle_type="car"), red) == "possible"
    assert match(report(colour="blue"), red) is None
    assert match(report(colour="red"), event(None, "missing")) is None


def test_made_up_details_never_raise_an_alert() -> None:
    sample = event(None, "missing", colour="red", sample=True)
    assert match(report(colour="red"), sample) is None


def test_maroon_counts_as_red() -> None:
    assert same_colour("red", "maroon")
    assert same_colour("dark red", "Maroon and white")
    assert not same_colour("red", "white")
