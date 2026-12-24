"""Runs pipeline 1 on one camera, from Start until Stop."""

import logging
import threading
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any
from uuid import uuid4

import cv2
import numpy as np

from app.clips import ClipMemory
from app.config import Settings
from app.contracts import Camera, CaptureEvent, Images, PipelineStatus, PlateStatus, ServiceState
from app.engine import Engine, Models
from app.events import Change
from app.images import Image, annotate, clear_plate, crop, jpeg, outline
from app.matching import match
from app.names import NAMES
from app.road import RoadFinder
from app.saving import SavingQueue
from app.source import Frame, Source, reversed_copy
from app.store import Store
from app.tracking import Detection

log = logging.getLogger("pipeline")

Send = Callable[[str, Any], None]
"""Sends one message to every open dashboard: its kind and its data."""
VIEW_WIDTH = 1280


class Runner:
    def __init__(self, settings: Settings, store: Store, send: Send) -> None:
        self._settings = settings
        self._store = store
        self._send = send
        self._lock = threading.Lock()
        self._loading = threading.Lock()
        self._models: Models | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._changed: Camera | None = None
        self._status = PipelineStatus()
        self._makes: dict[str, str] = {}
        """Make and model of the vehicles of this run, for the live picture."""
        self._view = threading.Condition()
        self._picture: bytes | None = None
        self._picture_number = 0
        self.viewers = 0

    @property
    def status(self) -> PipelineStatus:
        return self._status

    def _set(self, **changes: Any) -> None:
        self._status = self._status.model_copy(update=changes)
        self._send("status", self._status)

    def set_details_state(self, state: ServiceState, detail: str | None) -> None:
        """Pipeline 2 runs on its own, but the dashboard shows one status for everything."""
        if (state, detail) != (self._status.details, self._status.details_detail):
            self._set(details=state, details_detail=detail)

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, *cameras: Camera, once: bool = False) -> PipelineStatus:
        """`once` plays each video one time, one after the other, instead of one in a loop."""
        with self._lock:
            if self.running:
                raise RuntimeError("the pipeline is already running")
            self._stop.clear()
            # Shown with the live picture, every record and every alert of a reversed run.
            cameras = tuple(
                c.model_copy(update={"name": f"{c.name} (Test)"}) if c.reverse else c
                for c in cameras
            )
            self._status = PipelineStatus(
                details=self._status.details, details_detail=self._status.details_detail
            )
            self._set(
                state="starting",
                camera_id=cameras[0].camera_id,
                camera_name=cameras[0].name,
                run_id=str(uuid4()),
                once=once,
                detail="Loading the models",
                detection="starting",
                plates="starting",
            )
            self._thread = threading.Thread(
                target=self._run, args=(cameras,), name="pipeline", daemon=True
            )
            self._thread.start()
            return self._status

    def stop(self) -> PipelineStatus:
        with self._lock:
            self._stop.set()
            if self._thread:
                self._thread.join(timeout=60)
            return self._status

    def update_camera(self, camera: Camera) -> None:
        """Changes to the road work at once, without a restart."""
        if self.running and self._status.camera_id == camera.camera_id:
            self._changed = camera

    def pictures(self, after: int, timeout: float = 5.0) -> tuple[int, bytes | None]:
        """The newest annotated picture, once there is one after number `after`."""
        with self._view:
            self._view.wait_for(lambda: self._picture_number > after, timeout)
            return self._picture_number, self._picture if self._picture_number > after else None

    def prepare(self) -> None:
        """Load the models before they are needed, so that the video starts right after a login."""

        def load() -> None:
            try:
                self._load()
                if not self.running:
                    self._set(detection="ready", plates="ready")
            except Exception:
                log.exception("the models could not be loaded. Start tries again")

        threading.Thread(target=load, name="prepare", daemon=True).start()

    def _load(self) -> Models:
        with self._loading:
            if self._models is None:
                self._models = Models.load(self._settings.models_dir)
            return self._models

    def _run(self, cameras: Sequence[Camera]) -> None:
        try:
            models = self._load()
            models.wake()
            counted, ended = 0, False
            for number, camera in enumerate(cameras):
                if number:
                    self._set(
                        camera_id=camera.camera_id,
                        camera_name=camera.name,
                        run_id=str(uuid4()),
                        counted=0,
                    )
                ended = self._play(camera, models)
                counted += self._status.counted
                if not ended:
                    break
            self._set(
                state="idle",
                detection="ready",
                plates="ready",
                fps=0,
                delay_ms=0,
                counted=counted,
                detail="The video has finished" if ended else None,
            )
        except Exception as error:
            log.exception("the pipeline stopped because of an error")
            reason = str(error) if isinstance(error, SourceError) else "Unexpected error, see logs"
            self._set(state="error", detail=reason, detection="error", plates="off", fps=0)

    def _play(self, camera: Camera, models: Models) -> bool:
        """Watch one camera or video. True when a video came to its end."""
        source = None if self._stop.is_set() else self._open(camera)
        if source is None:
            return False
        try:
            self._set(
                state="running",
                detail=None,
                started_at=datetime.now(UTC),
                device=models.detector.device,
                detection="running",
                plates="running",
            )
            with (
                ThreadPoolExecutor(2, "checks") as checks,
                SavingQueue(partial(self._save, camera)) as saving,
            ):
                if self._status.once:
                    self._wait_for_viewer()
                source.start()
                self._watch(camera, source, models, checks, saving)
            return source.ended
        finally:
            source.stop()

    def _wait_for_viewer(self, seconds: float = 5.0) -> None:
        """A video that plays once must not begin before the page that shows it is open."""
        end = time.monotonic() + seconds
        while self.viewers <= 0 and time.monotonic() < end and not self._stop.is_set():
            time.sleep(0.05)

    def _open(self, camera: Camera) -> Source | None:
        """The camera or video, or None when Stop was pressed while it was being prepared."""
        address = self._store.camera_source(camera.camera_id)
        video = camera.source_kind == "video"
        if video:
            if not self._settings.videos_allowed:
                raise SourceError("Only RTSP cameras are allowed in production")
            if not Path(address).is_file():
                raise SourceError("The video file is missing. See the README for where to put it")
            if camera.reverse:
                self._set(detail="Preparing the reversed test video")
                backwards = reversed_copy(Path(address), self._settings.videos_dir, self._stop)
                if backwards is None:
                    return None
                address = str(backwards)
        return Source(address, video=video, once=self._status.once)

    def _watch(
        self,
        camera: Camera,
        source: Source,
        models: Models,
        checks: ThreadPoolExecutor,
        saving: SavingQueue,
    ) -> None:
        video = camera.source_kind == "video"
        clip = Path(self._store.camera_source(camera.camera_id))
        memory = ClipMemory(self._settings.clips_dir, camera, clip) if video else None
        self._changed = None
        self._makes = {}
        engine = Engine(
            models,
            camera.sides,
            road=_road_finder(camera),
            looped=video,
            background=checks.submit,
        )
        if memory:
            # A record that was cleared must not come back.
            engine.events.recall([v for v in memory.load() if self._store.event(v.event_id)])
        number, play = 0, 0
        fps, reported = 0.0, 0.0
        previous = time.monotonic()
        while not self._stop.is_set():
            frame = source.next(number)
            if frame is None:
                if source.ended:
                    break
                if source.failed:
                    raise SourceError("The video cannot be opened")
                if not video and not source.connected and self._status.state != "reconnecting":
                    self._set(state="reconnecting", detail="Waiting for the camera")
                continue
            if self._status.state == "reconnecting":
                self._set(state="running", detail=None)
            changed, self._changed = self._changed, None
            if changed:
                engine.events.sides, engine.events.road = changed.sides, _road_finder(changed)
            if frame.play != play:
                changes = engine.events.next_loop() if video else engine.events.finish()
                _add(saving, changes, frame)
                play = frame.play
            number = frame.number
            detections, changes = engine.frame(frame.image, frame.at, frame.t)
            _add(saving, changes, frame)
            self._show(frame, engine, detections)

            now = time.monotonic()
            fps = 0.9 * fps + 0.1 / max(now - previous, 1e-3) if fps else 1 / (now - previous)
            previous = now
            if now - reported > 1:
                reported = now
                self._find_road(camera.camera_id, engine)
                self._set(
                    fps=round(fps, 1),
                    delay_ms=round((now - frame.clock) * 1000),
                    counted=engine.events.counted,
                )
        last = source.next(0, timeout=0) or None
        changes = engine.events.finish()
        if last or changes:
            _add(saving, changes, last)
        if memory:
            memory.save(engine.events.earlier)
        self._set(counted=engine.events.counted)

    def _find_road(self, camera_id: str, engine: Engine) -> None:
        found = engine.events.road.find(engine.events.sides) if engine.events.road else None
        camera = self._store.camera(camera_id)
        if found is None or camera is None or not camera.road_auto:
            return
        engine.events.sides, seen = found
        camera = camera.model_copy(update={"sides": found[0], "road_vehicles": seen})
        self._send("camera", self._store.save_camera(camera))

    def _save(self, camera: Camera, change: Change, clock: float | None) -> None:
        try:
            self._save_event(camera, change, clock)
        except Exception:
            log.exception("a vehicle could not be saved")

    def _save_event(self, camera: Camera, change: Change, clock: float | None) -> None:
        vehicle = change.vehicle
        old = None if change.new else self._store.event(vehicle.event_id)
        images = old.images if old else None
        if images is None or change.new_pictures:
            images = self._save_pictures(change, images)
        event = CaptureEvent(
            event_id=vehicle.event_id,
            camera_id=camera.camera_id,
            camera_name=camera.name,
            run_id=self._status.run_id or "",
            side=vehicle.side.name if vehicle.side else None,
            first_seen_at=vehicle.started_at,
            last_seen_at=vehicle.last_seen_at,
            vehicle_type=change.vehicle_type,
            type_confidence=change.type_confidence,
            plate=change.plate,
            wrong_way=change.wrong_way,
            notes=change.notes if change.final or not old else old.notes,
            images=images,
            times_seen=change.times_seen,
            delay_ms=round((time.monotonic() - clock) * 1000) if clock else None,
            final=change.final,
        )
        self._store.save_event(event)
        saved = self._store.event(event.event_id) or event
        self._send("vehicle", saved)
        self.details_saved(saved)

    def details_saved(self, event: CaptureEvent) -> None:
        """Called for each saved record, and again when its make and model arrive."""
        words = [w for w in (event.details.make, event.details.model) if w]
        if words and event.run_id == self._status.run_id:
            self._makes[event.event_id] = " ".join(words)
        self.check_reports(event)

    def check_reports(self, event: CaptureEvent) -> None:
        for report in self._store.reports("searching"):
            level = match(report, event)
            # Late details of a vehicle that has already left are not a new sighting.
            if level is None or (event.final and event.last_seen_at < report.created_at):
                continue
            now = datetime.now(UTC)
            alert = self._store.raise_alert(
                report.report_id, event.event_id, level, now, passed_at=event.first_seen_at
            )
            if alert:
                self._send("alert", alert)

    def _save_pictures(self, change: Change, old: Images | None) -> Images:
        event_id = change.vehicle.event_id
        folder = self._store.images / event_id[:2] / event_id
        folder.mkdir(parents=True, exist_ok=True)
        # A new name for each version, because browsers keep pictures they already have.
        version = f"{time.time_ns() // 1_000_000:x}"

        def save(name: str, image: Image) -> str:
            path = folder / f"{name}-{version}.jpg"
            path.write_bytes(jpeg(image))
            return path.relative_to(self._store.images).as_posix()

        out = old.model_copy() if old else None
        shot = change.shot
        if shot.frame.size:
            label = NAMES[change.vehicle_type.value]
            if change.plate.status is PlateStatus.READ:
                label = f"{label}  {change.plate.text}"
            frame = save("frame", annotate(shot.frame, shot.box, label))
            vehicle = save("vehicle", crop(shot.frame, shot.box, pad=0.06))
            if out:
                out.frame, out.vehicle = frame, vehicle
            else:
                out = Images(frame=frame, vehicle=vehicle)
        if out is None:
            raise ValueError("a new vehicle has no picture")
        if change.plate_shot:
            marked = annotate(change.plate_shot.vehicle, change.plate_shot.read.box, "")
            out.plate_annotated = save("plate-marked", marked)
            out.plate = save("plate", clear_plate(change.plate_shot))
        return out

    def _show(self, frame: Frame, engine: Engine, detections: list[Detection]) -> None:
        """Draw the live picture, only while somebody watches."""
        if self.viewers <= 0:
            return
        height, width = frame.image.shape[:2]
        scale = min(1.0, VIEW_WIDTH / width)
        view = cv2.resize(frame.image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        for side in engine.events.sides:
            points = np.array(side.zone) * [view.shape[1], view.shape[0]]
            cv2.polylines(view, [points.astype(np.int32)], True, (255, 255, 255), 1, cv2.LINE_AA)
        # The nearest last, so that its label lies on top.
        for vehicle in sorted(engine.events.visible(frame.t), key=lambda v: v.box[3]):
            x1, y1, x2, y2 = (int(v * scale) for v in vehicle.box)
            if vehicle.sent is None:
                # Still far away. A thin line shows that it is being followed.
                cv2.rectangle(view, (x1, y1), (x2, y2), (255, 255, 255), 1)
                continue
            category = vehicle.category()
            label = NAMES[category[0].value] if category else ""
            # Far away the vehicles stand close together and long labels would cover them.
            size = (y2 - y1) / view.shape[0]
            if size > 0.13:
                label = self._makes.get(vehicle.event_id, label)
            elif size < 0.09:
                outline(view, (x1, y1, x2, y2), "")
                continue
            plate = vehicle.plate.result(False)
            if plate.status is PlateStatus.READ:
                label = f"{label} {plate.text}"
            outline(view, (x1, y1, x2, y2), label)
        with self._view:
            self._picture = jpeg(view, 78)
            self._picture_number += 1
            self._view.notify_all()


def _add(saving: SavingQueue, changes: list[Change], frame: Frame | None) -> None:
    for change in changes:
        saving.add(change, frame.clock if frame else None)


def _road_finder(camera: Camera) -> RoadFinder | None:
    # A clip played backwards would teach it the wrong direction.
    return RoadFinder(camera.road_vehicles) if camera.road_auto and not camera.reverse else None


class SourceError(Exception):
    """A problem with the camera or video, in words that can be shown to the operator."""
