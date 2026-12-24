from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.contracts import (
    CaptureEvent,
    Details,
    Images,
    PlateResult,
    PlateStatus,
    ReportInput,
    VehicleType,
)
from app.store import Store

NOW = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def store(tmp_path: Path) -> Store:
    store = Store(tmp_path / "test.db", tmp_path / "images")
    store.save_event(
        CaptureEvent(
            event_id="e",
            camera_id="c",
            camera_name="Main Road",
            run_id="r",
            first_seen_at=NOW,
            last_seen_at=NOW,
            vehicle_type=VehicleType.CAR,
            type_confidence=0.9,
            plate=PlateResult(status=PlateStatus.UNCLEAR, text="T5855"),
            images=Images(frame="f", vehicle="v"),
        )
    )
    return store


def test_one_vehicle_alerts_once(store: Store) -> None:
    report = store.add_report(ReportInput(plate="T3855"), NOW).report_id
    assert store.raise_alert(report, "e", "exact", NOW)
    assert store.raise_alert(report, "e", "exact", NOW) is None


def test_the_next_pass_alerts_again(store: Store) -> None:
    report = store.add_report(ReportInput(plate="T3855"), NOW).report_id
    first = store.raise_alert(report, "e", "exact", NOW, passed_at=NOW)
    assert first
    later = NOW + timedelta(minutes=1)
    store.handle_alert(first.alert_id, "confirmed", later)
    assert store.raise_alert(report, "e", "exact", later, passed_at=NOW) is None
    again = store.raise_alert(report, "e", "exact", later, passed_at=later + timedelta(minutes=1))
    assert again and again.status == "open"


def test_a_wrong_match_stays_away_until_the_plate_is_certain(store: Store) -> None:
    report = store.add_report(ReportInput(plate="T3855"), NOW).report_id
    first = store.raise_alert(report, "e", "possible", NOW)
    assert first
    store.handle_alert(first.alert_id, "dismissed", NOW)
    assert store.raise_alert(report, "e", "possible", NOW) is None

    again = store.raise_alert(report, "e", "exact", NOW)
    assert again and (again.status, again.level) == ("open", "exact")
    store.handle_alert(first.alert_id, "dismissed", NOW)
    assert store.raise_alert(report, "e", "exact", NOW) is None


def test_vehicles_are_found_by_damage_and_stickers(store: Store) -> None:
    assert store.events(shows="damage")[1] == store.events(text="damage")[1] == 0
    store.save_details("e", Details(status="done", decoration=["Sticker on the roof"]))
    assert store.events(shows="decoration")[1] == store.events(text="sticker")[1] == 1
    assert store.events(shows="damage")[1] == store.events(text="decoration")[1] == 0
