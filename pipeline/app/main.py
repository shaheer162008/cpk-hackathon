"""The pipeline's HTTP and WebSocket interface. Only the website talks to it."""

import logging
import secrets
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Query, UploadFile, WebSocket
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app.clips import forget
from app.config import Settings
from app.contracts import (
    Alert,
    Camera,
    CameraInput,
    CameraUpdate,
    CaptureEvent,
    Details,
    PipelineStatus,
    Report,
    ReportInput,
    VehicleType,
)
from app.default_camera import DEFAULT_CAMERA, DEFAULT_ROAD_VEHICLES, DEFAULT_SIDES
from app.details import DetailsWorker
from app.images import jpeg
from app.live import Hub, ticket_is_valid
from app.matching import match
from app.models import PlateModels
from app.runner import Runner
from app.source import middle_picture
from app.store import Store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # It logs every address it calls.
log = logging.getLogger("pipeline")

settings = Settings()  # type: ignore[call-arg]
hub = Hub()
store = Store(settings.database, settings.images_dir)
runner = Runner(settings, store, hub.send)

MAX_VIDEO_BYTES = 1024**3


def find_plate(image: Any) -> tuple[int, int, int, int] | None:
    global _plates
    if _plates is None:
        # On the processor: preparing a model for the graphics card while the live video uses it
        # holds the video up.
        _plates = PlateModels(settings.models_dir, prefer_graphics=False)
    found = _plates.read(image)
    return found.box if found else None


_plates: PlateModels | None = None


def _details_saved(event: CaptureEvent) -> None:
    hub.send("vehicle", event)
    runner.details_saved(event)


details = DetailsWorker(settings, store, find_plate, _details_saved, runner.set_details_state)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    hub.attach()
    if store.camera(DEFAULT_CAMERA) is None and settings.videos_allowed:
        camera = Camera(
            camera_id=DEFAULT_CAMERA,
            name="Main Road",
            source_kind="video",
            source_label=settings.default_video.name,
            sides=DEFAULT_SIDES,
            road_vehicles=DEFAULT_ROAD_VEHICLES,
            play_at_login=True,
            is_default=True,
        )
        store.add_camera(camera, str(settings.default_video), datetime.now(UTC))
    elif settings.videos_allowed:
        # The folder may have moved since the database was made.
        store.set_source(DEFAULT_CAMERA, str(settings.default_video))
    details.start()
    if _login_video():
        runner.prepare()
    yield
    details.stop()
    await run_in_threadpool(runner.stop)
    store.close()


def signed_in(authorization: Annotated[str, Header()] = "") -> None:
    if not secrets.compare_digest(authorization, f"Bearer {settings.app_secret}"):
        raise HTTPException(401, "Not allowed")


app = FastAPI(title="Vehicle Watch pipeline", lifespan=lifespan, docs_url=None, redoc_url=None)
allowed = [Depends(signed_in)]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# Start and stop


@app.get("/pipeline", dependencies=allowed)
def pipeline_status() -> PipelineStatus:
    return runner.status


class StartInput(BaseModel):
    camera_id: str


@app.post("/pipeline/start", dependencies=allowed)
def start(chosen: StartInput) -> PipelineStatus:
    camera = _camera(chosen.camera_id)
    if camera.source_kind == "video" and not settings.videos_allowed:
        raise HTTPException(403, "Only RTSP cameras are allowed in production")
    try:
        return runner.start(camera)
    except RuntimeError as error:
        raise HTTPException(409, "The pipeline is already running") from error


def _login_video() -> Camera | None:
    """The video that plays once after a login. None in production."""
    if not settings.videos_allowed:
        return None
    return next((c for c in store.cameras() if c.play_at_login and c.source_kind == "video"), None)


@app.post("/pipeline/play-once", dependencies=allowed)
def play_once() -> PipelineStatus:
    """The website calls this after a login. Does nothing when something already runs."""
    camera = _login_video()
    if camera is None:
        return runner.status
    try:
        return runner.start(camera, once=True)
    except RuntimeError:
        return runner.status


@app.post("/pipeline/stop", dependencies=allowed)
def stop() -> PipelineStatus:
    return runner.stop()


# Cameras


class CameraList(BaseModel):
    cameras: list[Camera]
    videos_allowed: bool


def _camera(camera_id: str) -> Camera:
    camera = store.camera(camera_id)
    if camera is None:
        raise HTTPException(404, "This camera does not exist")
    return camera


@app.get("/cameras", dependencies=allowed)
def cameras() -> CameraList:
    found = store.cameras()
    if not settings.videos_allowed:
        found = [c for c in found if c.source_kind == "rtsp"]
    return CameraList(cameras=found, videos_allowed=settings.videos_allowed)


@app.post("/cameras", dependencies=allowed, status_code=201)
def add_camera(new: CameraInput) -> Camera:
    address = urlsplit(new.rtsp_url)
    label = f"{address.scheme}://{address.hostname or ''}{address.path}"
    camera = Camera(camera_id=str(uuid4()), name=new.name, source_kind="rtsp", source_label=label)
    return store.add_camera(camera, new.rtsp_url, datetime.now(UTC))


@app.post("/cameras/video", dependencies=allowed, status_code=201)
async def add_video(file: UploadFile) -> Camera:
    if not settings.videos_allowed:
        raise HTTPException(403, "Only RTSP cameras are allowed in production")
    name = Path(file.filename or "video.mp4").name
    if Path(name).suffix.lower() not in {".mp4", ".mov", ".avi", ".mkv", ".webm"}:
        raise HTTPException(415, "Use an MP4, MOV, AVI, MKV or WebM video")
    settings.videos_dir.mkdir(parents=True, exist_ok=True)
    camera_id = str(uuid4())
    path = settings.videos_dir / f"{camera_id}{Path(name).suffix.lower()}"
    size = 0
    try:
        with path.open("wb") as out:
            while part := await file.read(1024 * 1024):
                size += len(part)
                if size > MAX_VIDEO_BYTES:
                    raise HTTPException(413, "The video is larger than 1 GB")
                await run_in_threadpool(out.write, part)
        if await run_in_threadpool(middle_picture, str(path), video=True) is None:
            raise HTTPException(415, "This file cannot be played as a video")
    except HTTPException:
        path.unlink(missing_ok=True)
        raise
    camera = Camera(
        camera_id=camera_id, name=Path(name).stem[:60], source_kind="video", source_label=name
    )
    return store.add_camera(camera, str(path), datetime.now(UTC))


@app.patch("/cameras/{camera_id}", dependencies=allowed)
def change_camera(camera_id: str, change: CameraUpdate) -> Camera:
    camera = _camera(camera_id)
    given = {k: getattr(change, k) for k in change.model_fields_set}
    if given.get("reverse") and camera.source_kind != "video":
        raise HTTPException(422, "Only a video can be played backwards")
    if given.get("play_at_login") and camera.source_kind != "video":
        raise HTTPException(422, "Only a video can be played once after login")
    if change.road_auto:
        given["road_vehicles"] = (
            0  # Start from nothing. The old lines stay until new ones are found.
        )
    elif change.sides and [s.zone for s in change.sides] != [s.zone for s in camera.sides]:
        given["road_auto"] = False
    camera = store.save_camera(camera.model_copy(update=given))
    runner.update_camera(camera)
    return camera


@app.delete("/cameras/{camera_id}", dependencies=allowed, status_code=204)
def delete_camera(camera_id: str) -> None:
    camera = _camera(camera_id)
    if runner.running and runner.status.camera_id == camera_id:
        raise HTTPException(409, "Stop the pipeline first")
    source = store.camera_source(camera_id)
    if not store.delete_camera(camera_id):
        raise HTTPException(409, "The default video cannot be removed")
    if camera.source_kind == "video":
        Path(source).unlink(missing_ok=True)
        forget(settings.clips_dir, camera_id)


@app.get("/cameras/{camera_id}/still", dependencies=allowed)
def still(camera_id: str) -> Response:
    """One picture from the camera, to draw the road sides on."""
    camera = _camera(camera_id)
    # Finding a place in a video takes seconds, and its picture never changes.
    kept = settings.data_dir / "stills" / f"{camera.camera_id}.jpg"
    if camera.source_kind == "video" and kept.exists():
        return Response(kept.read_bytes(), media_type="image/jpeg")
    image = middle_picture(
        store.camera_source(camera.camera_id), video=camera.source_kind == "video"
    )
    if image is None:
        raise HTTPException(502, "No picture from this camera")
    data = jpeg(image)
    if camera.source_kind == "video":
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_bytes(data)
    return Response(data, media_type="image/jpeg")


# Vehicles


class VehicleList(BaseModel):
    vehicles: list[CaptureEvent]
    total: int


@app.get("/vehicles", dependencies=allowed)
def vehicles(
    q: str | None = None,
    plate: str | None = None,
    vehicle_type: Annotated[list[VehicleType] | None, Query()] = None,
    plate_status: Literal["read", "unclear", "missing", "checking"] | None = None,
    colour: str | None = None,
    make: str | None = None,
    model: str | None = None,
    camera_id: str | None = None,
    run_id: str | None = None,
    wrong_way: bool | None = None,
    details: Literal["pending", "done", "failed"] | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    oldest_first: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> VehicleList:
    found, total = store.events(
        text=q,
        plate="".join(c for c in plate if c.isalnum()) if plate else None,
        vehicle_types=[t.value for t in vehicle_type] if vehicle_type else None,
        plate_status=plate_status,
        colour=colour,
        make=make,
        model=model,
        camera_id=camera_id,
        run_id=run_id,
        wrong_way=wrong_way,
        details=details,
        since=since.astimezone(UTC) if since else None,
        until=until.astimezone(UTC) if until else None,
        oldest_first=oldest_first,
        limit=limit,
        offset=offset,
    )
    return VehicleList(vehicles=found, total=total)


@app.get("/vehicles/{event_id}", dependencies=allowed)
def vehicle(event_id: str) -> CaptureEvent:
    found = store.event(event_id)
    if found is None:
        raise HTTPException(404, "This vehicle does not exist")
    return found


@app.put("/vehicles/{event_id}/details", dependencies=allowed)
def save_details(event_id: str, new: Details) -> CaptureEvent:
    saved = store.save_details(event_id, new)
    if saved is None:
        raise HTTPException(404, "This vehicle does not exist")
    _details_saved(saved)
    return saved


@app.delete("/vehicles", dependencies=allowed)
def clear_vehicles() -> dict[str, int]:
    if runner.running:
        raise HTTPException(409, "Stop the pipeline first")
    removed = store.clear_events()
    hub.send("cleared", None)
    return {"removed": removed}


@app.get("/media/{path:path}", dependencies=allowed)
def media(path: str) -> FileResponse:
    file = (store.images / path).resolve()
    if not file.is_relative_to(store.images.resolve()) or not file.is_file():
        raise HTTPException(404, "No such picture")
    return FileResponse(file, headers={"Cache-Control": "private, max-age=31536000, immutable"})


# Reports of stolen vehicles and their alerts


class ReportList(BaseModel):
    reports: list[Report]


class AlertList(BaseModel):
    alerts: list[Alert]


@app.get("/reports", dependencies=allowed)
def reports(status: Literal["searching", "caught"] | None = None) -> ReportList:
    return ReportList(reports=store.reports(status))


@app.post("/reports", dependencies=allowed, status_code=201)
def add_report(new: ReportInput) -> Report:
    if not new.plate and not (new.make or new.model or new.colour) and not new.event_id:
        raise HTTPException(422, "Give a number plate, or at least a make, model or colour")
    report = store.add_report(new, datetime.now(UTC))
    # Look through what was already recorded, so the report shows where the vehicle was before.
    offset = 0
    while True:
        found, total = store.events(limit=200, offset=offset)
        for event in found:
            level = match(report, event)
            if level:
                at = event.last_seen_at
                store.raise_alert(report.report_id, event.event_id, level, at, "past")
        offset += 200
        if offset >= total:
            break
    saved = store.report(report.report_id) or report
    hub.send("report", saved)
    return saved


@app.get("/reports/{report_id}/sightings", dependencies=allowed)
def sightings(report_id: str) -> AlertList:
    found = store.alerts(report_id=report_id)
    return AlertList(alerts=sorted(found, key=lambda a: a.event.last_seen_at, reverse=True))


class CaughtInput(BaseModel):
    caught: bool


@app.post("/reports/{report_id}/caught", dependencies=allowed)
def set_caught(report_id: str, new: CaughtInput) -> Report:
    report = store.set_caught(report_id, datetime.now(UTC) if new.caught else None)
    if report is None:
        raise HTTPException(404, "This report does not exist")
    hub.send("report", report)
    return report


@app.delete("/reports/{report_id}", dependencies=allowed, status_code=204)
def delete_report(report_id: str) -> None:
    if not store.delete_report(report_id):
        raise HTTPException(404, "This report does not exist")
    hub.send("report_deleted", {"report_id": report_id})


@app.get("/alerts", dependencies=allowed)
def alerts(status: Literal["open", "confirmed", "dismissed"] | None = None) -> AlertList:
    return AlertList(alerts=store.alerts(status))


class AlertAction(BaseModel):
    status: Literal["confirmed", "dismissed"]


@app.post("/alerts/{alert_id}", dependencies=allowed)
def handle_alert(alert_id: str, action: AlertAction) -> Alert:
    alert = store.handle_alert(alert_id, action.status, datetime.now(UTC))
    if alert is None:
        raise HTTPException(404, "This alert does not exist")
    hub.send("alert", alert)
    return alert


@app.get("/stats", dependencies=allowed)
def stats(since: datetime | None = None, run_id: str | None = None) -> dict[str, Any]:
    return store.stats(since.astimezone(UTC) if since else None, run_id)


# Live


@app.get("/live.mjpeg", dependencies=allowed)
def live_picture() -> StreamingResponse:
    def pictures() -> Iterator[bytes]:
        runner.viewers += 1
        number, idle_since = 0, time.monotonic()
        try:
            while time.monotonic() - idle_since < 30:
                number, picture = runner.pictures(number)
                if picture is None:
                    continue
                idle_since = time.monotonic()
                size = f"Content-Length: {len(picture)}"
                head = f"--frame\r\nContent-Type: image/jpeg\r\n{size}\r\n\r\n"
                yield head.encode() + picture + b"\r\n"
        finally:
            runner.viewers -= 1

    kind = "multipart/x-mixed-replace; boundary=frame"
    return StreamingResponse(pictures(), media_type=kind, headers={"Cache-Control": "no-store"})


@app.websocket("/ws")
async def live(socket: WebSocket, ticket: str = "") -> None:
    if not ticket_is_valid(ticket, settings.app_secret):
        await socket.close(4401)
        return
    await socket.accept()
    await hub.serve(socket, [("status", runner.status)])
