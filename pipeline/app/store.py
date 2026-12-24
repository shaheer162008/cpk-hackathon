"""The database: SQLite, with pictures kept as files. Only this module knows about either."""

import json
import shutil
import sqlite3
import threading
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.colours import alike
from app.contracts import (
    Alert,
    Camera,
    CaptureEvent,
    Details,
    Images,
    PlateResult,
    Report,
    ReportInput,
    Side,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS cameras (
    camera_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    source_kind TEXT NOT NULL,
    source TEXT NOT NULL,
    source_label TEXT NOT NULL,
    sides TEXT NOT NULL DEFAULT '[]',
    road_auto INTEGER NOT NULL DEFAULT 1,
    road_vehicles INTEGER NOT NULL DEFAULT 0,
    reverse INTEGER NOT NULL DEFAULT 0,
    play_at_login INTEGER NOT NULL DEFAULT 0,
    is_default INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    camera_id TEXT NOT NULL,
    camera_name TEXT NOT NULL,
    side TEXT,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    vehicle_type TEXT NOT NULL,
    type_confidence REAL NOT NULL,
    plate_status TEXT NOT NULL,
    plate_text TEXT,
    plate_confidence REAL,
    wrong_way INTEGER NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '[]',
    images TEXT NOT NULL,
    details_status TEXT NOT NULL DEFAULT 'pending',
    make TEXT,
    model TEXT,
    colour TEXT,
    details TEXT NOT NULL,
    times_seen INTEGER NOT NULL DEFAULT 1,
    delay_ms INTEGER,
    final INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS events_by_time ON events (first_seen_at DESC);
CREATE INDEX IF NOT EXISTS events_by_plate ON events (plate_text);
CREATE INDEX IF NOT EXISTS events_by_run ON events (run_id);
CREATE INDEX IF NOT EXISTS events_by_details ON events (details_status, final);
CREATE TABLE IF NOT EXISTS reports (
    report_id TEXT PRIMARY KEY,
    plate TEXT,
    vehicle_type TEXT,
    make TEXT,
    model TEXT,
    colour TEXT,
    note TEXT,
    event_id TEXT,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    caught_at TEXT
);
CREATE TABLE IF NOT EXISTS alerts (
    alert_id TEXT PRIMARY KEY,
    report_id TEXT NOT NULL REFERENCES reports ON DELETE CASCADE,
    event_id TEXT NOT NULL REFERENCES events ON DELETE CASCADE,
    level TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    handled_at TEXT,
    UNIQUE (report_id, event_id)
);
"""

Rows = list[sqlite3.Row]


class Store:
    """Safe to share between threads: one connection, one user at a time."""

    def __init__(self, database: Path, images: Path) -> None:
        database.parent.mkdir(parents=True, exist_ok=True)
        images.mkdir(parents=True, exist_ok=True)
        self.images = images
        self._lock = threading.RLock()
        self._db = sqlite3.connect(database, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = NORMAL")
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.executescript(SCHEMA)
        self._upgrade()

    def _upgrade(self) -> None:
        """Add what a database from an earlier version does not have yet."""
        known = {row["name"] for row in self._all("PRAGMA table_info(cameras)")}
        if "road_auto" not in known:
            self._run("ALTER TABLE cameras ADD COLUMN road_auto INTEGER NOT NULL DEFAULT 1")
            self._run("ALTER TABLE cameras ADD COLUMN road_vehicles INTEGER NOT NULL DEFAULT 0")
        if "play_at_login" not in known:
            self._run("ALTER TABLE cameras ADD COLUMN play_at_login INTEGER NOT NULL DEFAULT 0")
            self._run("UPDATE cameras SET play_at_login = 1 WHERE is_default = 1")
        for row in self._all("SELECT camera_id, sides FROM cameras"):
            sides = json.loads(row["sides"])
            if any("enabled" in side for side in sides):  # Sides could be switched off before.
                for side in sides:
                    side.pop("enabled", None)
                self._run(
                    "UPDATE cameras SET sides = ? WHERE camera_id = ?",
                    [json.dumps(sides), row["camera_id"]],
                )

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _run(self, sql: str, values: Iterable[Any] | dict[str, Any] = ()) -> int:
        with self._lock:
            return self._db.execute(
                sql, values if isinstance(values, dict) else tuple(values)
            ).rowcount

    def _all(self, sql: str, values: Iterable[Any] = ()) -> Rows:
        with self._lock:
            return self._db.execute(sql, tuple(values)).fetchall()

    def _one(self, sql: str, values: Iterable[Any] = ()) -> sqlite3.Row | None:
        with self._lock:
            return self._db.execute(sql, tuple(values)).fetchone()

    # Cameras

    def cameras(self) -> list[Camera]:
        rows = self._all("SELECT * FROM cameras ORDER BY is_default DESC, created_at")
        return [_camera(r) for r in rows]

    def camera(self, camera_id: str) -> Camera | None:
        row = self._one("SELECT * FROM cameras WHERE camera_id = ?", [camera_id])
        return _camera(row) if row else None

    def camera_source(self, camera_id: str) -> str:
        """The file or RTSP address. May hold a password: never log it or send it out."""
        row = self._one("SELECT source FROM cameras WHERE camera_id = ?", [camera_id])
        if row is None:
            raise KeyError(camera_id)
        return row["source"]

    def add_camera(self, camera: Camera, source: str, at: datetime) -> Camera:
        self._run(
            "INSERT INTO cameras (camera_id, name, source_kind, source, source_label, sides, "
            "road_auto, road_vehicles, reverse, play_at_login, is_default, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                camera.camera_id,
                camera.name,
                camera.source_kind,
                source,
                camera.source_label,
                _sides(camera.sides),
                camera.road_auto,
                camera.road_vehicles,
                camera.reverse,
                camera.play_at_login,
                camera.is_default,
                at.isoformat(),
            ],
        )
        return camera

    def save_camera(self, camera: Camera) -> Camera:
        with self._lock:
            if camera.play_at_login:
                self._run("UPDATE cameras SET play_at_login = 0")  # Only one plays at login.
            self._run(
                "UPDATE cameras SET name = ?, sides = ?, road_auto = ?, road_vehicles = ?, "
                "reverse = ?, play_at_login = ? WHERE camera_id = ?",
                [
                    camera.name,
                    _sides(camera.sides),
                    camera.road_auto,
                    camera.road_vehicles,
                    camera.reverse,
                    camera.play_at_login,
                    camera.camera_id,
                ],
            )
        return camera

    def set_source(self, camera_id: str, source: str) -> None:
        self._run("UPDATE cameras SET source = ? WHERE camera_id = ?", [source, camera_id])

    def delete_camera(self, camera_id: str) -> bool:
        sql = "DELETE FROM cameras WHERE camera_id = ? AND is_default = 0"
        return self._run(sql, [camera_id]) > 0

    # Capture events

    def save_event(self, event: CaptureEvent) -> None:
        """Insert, or update everything pipeline 1 knows. Details belong to pipeline 2."""
        row = {
            "event_id": event.event_id,
            "run_id": event.run_id,
            "camera_id": event.camera_id,
            "camera_name": event.camera_name,
            "side": event.side,
            "first_seen_at": event.first_seen_at.isoformat(),
            "last_seen_at": event.last_seen_at.isoformat(),
            "vehicle_type": event.vehicle_type.value,
            "type_confidence": event.type_confidence,
            "plate_status": event.plate.status.value,
            "plate_text": event.plate.text,
            "plate_confidence": event.plate.confidence,
            "wrong_way": event.wrong_way,
            "notes": json.dumps(event.notes),
            "images": event.images.model_dump_json(),
            "details": event.details.model_dump_json(),
            "times_seen": event.times_seen,
            "delay_ms": event.delay_ms,
            "final": event.final,
        }
        update = ", ".join(f"{c} = excluded.{c}" for c in row if c not in {"event_id", "details"})
        # These belong to its first picture in a run. A clip played in a new run moves the record
        # to that run.
        for column in ("first_seen_at", "delay_ms"):
            update = update.replace(
                f"{column} = excluded.{column}",
                f"{column} = iif(run_id = excluded.run_id, {column}, excluded.{column})",
            )
        self._run(
            f"INSERT INTO events ({', '.join(row)}) VALUES ({', '.join(':' + c for c in row)}) "
            f"ON CONFLICT (event_id) DO UPDATE SET {update}",
            row,
        )

    def event(self, event_id: str) -> CaptureEvent | None:
        row = self._one("SELECT * FROM events WHERE event_id = ?", [event_id])
        return _event(row) if row else None

    def events(
        self,
        *,
        text: str | None = None,
        plate: str | None = None,
        vehicle_types: list[str] | None = None,
        plate_status: str | None = None,
        colour: str | None = None,
        make: str | None = None,
        model: str | None = None,
        camera_id: str | None = None,
        run_id: str | None = None,
        wrong_way: bool | None = None,
        details: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        oldest_first: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[CaptureEvent], int]:
        where: list[str] = []
        values: list[Any] = []

        def add(sql: str, *new: Any) -> None:
            where.append(sql)
            values.extend(new)

        for word in (text or "").split():
            columns = ("plate_text", "vehicle_type", "camera_name", "make", "model", "colour")
            likes = [f"{c} LIKE ? ESCAPE '\\'" for c in columns] + ["details LIKE ? ESCAPE '\\'"]
            names = [n for n in alike(word) if n != word.lower()]
            likes += ["colour LIKE ? ESCAPE '\\'"] * len(names)
            words = [word] * (len(columns) + 1) + names
            add(f"({' OR '.join(likes)})", *[_like(w) for w in words])
        if plate:
            add("plate_text LIKE ? ESCAPE '\\'", _like(plate))
        if vehicle_types:
            add(f"vehicle_type IN ({', '.join('?' * len(vehicle_types))})", *vehicle_types)
        if colour:
            names = alike(colour)
            likes = " OR ".join(["colour LIKE ? ESCAPE '\\'"] * len(names))
            add(f"({likes})", *[_like(name) for name in names])
        for column, value in (("make", make), ("model", model)):
            if value:
                add(f"{column} LIKE ? ESCAPE '\\'", _like(value))
        for column, value in (
            ("plate_status", plate_status),
            ("camera_id", camera_id),
            ("run_id", run_id),
            ("details_status", details),
        ):
            if value:
                add(f"{column} = ?", value)
        if wrong_way is not None:
            add("wrong_way = ?", wrong_way)
        if since:
            add("last_seen_at >= ?", since.isoformat())
        if until:
            add("first_seen_at <= ?", until.isoformat())
        condition = f"WHERE {' AND '.join(where)}" if where else ""
        order = "ASC" if oldest_first else "DESC"
        rows = self._all(
            f"SELECT * FROM events {condition} ORDER BY first_seen_at {order}, event_id "
            "LIMIT ? OFFSET ?",
            [*values, limit, offset],
        )
        count = self._one(f"SELECT count(*) AS n FROM events {condition}", values)
        return [_event(r) for r in rows], count["n"] if count else 0

    def save_details(self, event_id: str, details: Details) -> CaptureEvent | None:
        changed = self._run(
            "UPDATE events SET details_status = ?, make = ?, model = ?, colour = ?, details = ? "
            "WHERE event_id = ?",
            [
                details.status,
                details.make,
                details.model,
                details.colour,
                details.model_dump_json(),
                event_id,
            ],
        )
        return self.event(event_id) if changed else None

    def waiting_for_details(self, limit: int = 20) -> list[CaptureEvent]:
        rows = self._all(
            "SELECT * FROM events WHERE details_status = 'pending' AND final = 1 "
            # A vehicle that can be named by its plate is worth the most to the operator.
            "ORDER BY plate_status = 'read' DESC, first_seen_at DESC LIMIT ?",
            [limit],
        )
        return [_event(r) for r in rows]

    def clear_events(self) -> int:
        """Delete every record and its pictures. Reports stay."""
        with self._lock:
            removed = self._run("DELETE FROM events")
            for folder in self.images.iterdir():
                if folder.is_dir():
                    shutil.rmtree(folder, ignore_errors=True)
            return removed

    # Reports of stolen vehicles, and the alerts they cause

    def add_report(self, new: ReportInput, at: datetime) -> Report:
        report = Report(report_id=str(uuid4()), created_at=at, **new.model_dump())
        self._run(
            "INSERT INTO reports VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)",
            [
                report.report_id,
                report.plate,
                report.vehicle_type.value if report.vehicle_type else None,
                report.make,
                report.model,
                report.colour,
                report.note,
                report.event_id,
                report.status,
                at.isoformat(),
            ],
        )
        return report

    _REPORTS = """
        SELECT r.*, count(e.event_id) AS sightings, max(e.last_seen_at) AS last_seen_at,
            (SELECT e2.camera_name FROM alerts a2 JOIN events e2 USING (event_id)
             WHERE a2.report_id = r.report_id AND a2.status != 'dismissed'
             ORDER BY e2.last_seen_at DESC LIMIT 1) AS last_seen_camera
        FROM reports r
        LEFT JOIN alerts a ON a.report_id = r.report_id AND a.status != 'dismissed'
        LEFT JOIN events e ON e.event_id = a.event_id
    """

    def reports(self, status: str | None = None) -> list[Report]:
        rows = self._all(
            f"{self._REPORTS} WHERE ? IS NULL OR r.status = ? "
            "GROUP BY r.report_id ORDER BY r.status = 'caught', r.created_at DESC",
            [status, status],
        )
        return [Report.model_validate(dict(r)) for r in rows]

    def report(self, report_id: str) -> Report | None:
        row = self._one(f"{self._REPORTS} WHERE r.report_id = ? GROUP BY r.report_id", [report_id])
        return Report.model_validate(dict(row)) if row else None

    def set_caught(self, report_id: str, caught_at: datetime | None) -> Report | None:
        with self._lock:
            self._run(
                "UPDATE reports SET status = ?, caught_at = ? WHERE report_id = ?",
                [
                    "caught" if caught_at else "searching",
                    caught_at.isoformat() if caught_at else None,
                    report_id,
                ],
            )
            if caught_at:
                self._run(
                    "UPDATE alerts SET status = 'confirmed', handled_at = ? "
                    "WHERE report_id = ? AND status = 'open'",
                    [caught_at.isoformat(), report_id],
                )
            return self.report(report_id)

    def delete_report(self, report_id: str) -> bool:
        return self._run("DELETE FROM reports WHERE report_id = ?", [report_id]) > 0

    def raise_alert(
        self,
        report_id: str,
        event_id: str,
        level: str,
        at: datetime,
        status: str = "open",
        passed_at: datetime | None = None,
    ) -> Alert | None:
        """The alert, when it is new or has become certain. One vehicle pass alerts once.

        `passed_at` is when this pass began. An answer from before it was about an earlier pass."""
        with self._lock:
            old = self._one(
                "SELECT alert_id, level, status, handled_at FROM alerts "
                "WHERE report_id = ? AND event_id = ?",
                [report_id, event_id],
            )
            if old is None:
                alert_id = str(uuid4())
                self._run(
                    "INSERT INTO alerts VALUES (?, ?, ?, ?, ?, ?, NULL)",
                    [alert_id, report_id, event_id, level, status, at.isoformat()],
                )
            elif old["level"] == "possible" and level == "exact" and old["status"] == "open":
                alert_id = old["alert_id"]
                self._run("UPDATE alerts SET level = 'exact' WHERE alert_id = ?", [alert_id])
            elif status == "open" and (
                # Recorded before the report was made, and now in front of the camera again.
                old["status"] == "past"
                # Turned down while the plate was still uncertain, and now it is read for certain.
                or ((old["status"], old["level"], level) == ("dismissed", "possible", "exact"))
                or (
                    passed_at is not None
                    and old["handled_at"] is not None
                    and datetime.fromisoformat(old["handled_at"]) < passed_at
                )
            ):
                alert_id = old["alert_id"]
                self._run(
                    "UPDATE alerts SET level = ?, status = 'open', created_at = ?, "
                    "handled_at = NULL WHERE alert_id = ?",
                    [level, at.isoformat(), alert_id],
                )
            else:
                return None
            return self.alert(alert_id)

    def alert(self, alert_id: str) -> Alert | None:
        row = self._one("SELECT * FROM alerts WHERE alert_id = ?", [alert_id])
        return self._alert(row) if row else None

    def alerts(
        self, status: str | None = None, report_id: str | None = None, limit: int = 100
    ) -> list[Alert]:
        rows = self._all(
            "SELECT * FROM alerts WHERE (? IS NULL OR status = ?) AND (? IS NULL OR report_id = ?)"
            " ORDER BY created_at DESC LIMIT ?",
            [status, status, report_id, report_id, limit],
        )
        return [a for r in rows if (a := self._alert(r))]

    def handle_alert(self, alert_id: str, status: str, at: datetime) -> Alert | None:
        self._run(
            "UPDATE alerts SET status = ?, handled_at = ? WHERE alert_id = ?",
            [status, at.isoformat(), alert_id],
        )
        return self.alert(alert_id)

    def _alert(self, row: sqlite3.Row) -> Alert | None:
        report, event = self.report(row["report_id"]), self.event(row["event_id"])
        if report is None or event is None:
            return None
        return Alert(
            alert_id=row["alert_id"],
            level=row["level"],
            status=row["status"],
            created_at=row["created_at"],
            handled_at=row["handled_at"],
            report=report,
            event=event,
        )

    # Numbers for the dashboard and analytics

    def stats(self, since: datetime | None = None, run_id: str | None = None) -> dict[str, Any]:
        condition = "(? IS NULL OR first_seen_at >= ?) AND (? IS NULL OR run_id = ?)"
        start = since.isoformat() if since else None
        values = [start, start, run_id, run_id]

        def count(column: str) -> dict[str, int]:
            rows = self._all(
                f"SELECT {column} AS k, count(*) AS n FROM events WHERE {condition} "
                f"AND {column} IS NOT NULL GROUP BY 1 ORDER BY n DESC",
                values,
            )
            return {str(r["k"]): r["n"] for r in rows}

        total = self._one(
            "SELECT count(*) AS vehicles, coalesce(sum(wrong_way), 0) AS wrong_way, "
            "avg(type_confidence) AS type_confidence, avg(plate_confidence) AS plate_confidence, "
            "avg(delay_ms) AS delay_ms, max(delay_ms) AS max_delay_ms "
            f"FROM events WHERE {condition}",
            values,
        )
        reports = self.reports()
        return {
            **(dict(total) if total else {}),
            "by_type": count("vehicle_type"),
            "by_plate": count("plate_status"),
            "by_camera": count("camera_name"),
            "by_colour": count("colour"),
            "by_make": count("make"),
            "by_model": count("make || ' ' || model"),
            "by_hour": count("substr(first_seen_at, 1, 13)"),
            "by_minute": count("substr(first_seen_at, 1, 16)"),
            "reports": {
                "total": len(reports),
                "searching": sum(r.status == "searching" for r in reports),
                "caught": sum(r.status == "caught" for r in reports),
                "found": sum(r.sightings > 0 for r in reports),
            },
            "open_alerts": len(self.alerts("open")),
        }


def _like(value: str) -> str:
    for special in "\\%_":
        value = value.replace(special, "\\" + special)
    return f"%{value}%"


def _sides(sides: list[Side]) -> str:
    return json.dumps([s.model_dump() for s in sides])


def _camera(row: sqlite3.Row) -> Camera:
    return Camera(
        camera_id=row["camera_id"],
        name=row["name"],
        source_kind=row["source_kind"],
        source_label=row["source_label"],
        sides=json.loads(row["sides"]),
        road_auto=bool(row["road_auto"]),
        road_vehicles=row["road_vehicles"],
        reverse=bool(row["reverse"]),
        play_at_login=bool(row["play_at_login"]),
        is_default=bool(row["is_default"]),
    )


def _event(row: sqlite3.Row) -> CaptureEvent:
    return CaptureEvent(
        event_id=row["event_id"],
        camera_id=row["camera_id"],
        camera_name=row["camera_name"],
        run_id=row["run_id"],
        side=row["side"],
        first_seen_at=row["first_seen_at"],
        last_seen_at=row["last_seen_at"],
        vehicle_type=row["vehicle_type"],
        type_confidence=row["type_confidence"],
        plate=PlateResult(
            status=row["plate_status"], text=row["plate_text"], confidence=row["plate_confidence"]
        ),
        wrong_way=bool(row["wrong_way"]),
        notes=json.loads(row["notes"]),
        images=Images.model_validate_json(row["images"]),
        details=Details.model_validate_json(row["details"]),
        times_seen=row["times_seen"],
        delay_ms=row["delay_ms"],
        final=bool(row["final"]),
    )
