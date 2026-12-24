"""Reads a camera or a video at its real speed. Always gives the newest frame, never a queue."""

import logging
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path

import av
import cv2
import numpy as np
from av.container import InputContainer as VideoContainer
from av.error import FFmpegError
from av.video.reformatter import ColorRange  # pyright: ignore[reportMissingModuleSource]

from app.images import Image

log = logging.getLogger("pipeline")


@dataclass(frozen=True)
class Frame:
    image: Image
    at: datetime
    """When the camera gave this frame."""
    clock: float
    """The same moment on this computer's steady clock."""
    t: float
    """Seconds on the source's own clock. Starts again with every play of a video."""
    play: int
    number: int


class Source:
    """Runs in its own thread, so that slow analysis skips frames instead of falling behind."""

    def __init__(self, address: str, *, video: bool, once: bool = False) -> None:
        self._address = address
        self._video = video
        self._once = once
        self._new = threading.Condition()
        self._frame: Frame | None = None
        self._stop = threading.Event()
        self._wanted = threading.Event()
        """Somebody waits for a frame. Turning one into a picture is slow, so others are skipped."""
        self._thread = threading.Thread(target=self._read, name="source", daemon=True)
        self.connected = False
        self.failed = False
        self.ended = False
        """A video that plays once has reached its end."""

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        with self._new:
            self._new.notify_all()
        self._thread.join(timeout=5)

    def next(self, after: int, timeout: float = 1.0) -> Frame | None:
        """The newest frame, once it is newer than frame number `after`."""
        self._wanted.set()
        with self._new:
            self._new.wait_for(
                lambda: (
                    self._stop.is_set()
                    or self.ended
                    or (self._frame and self._frame.number > after)
                ),
                timeout,
            )
            frame = self._frame
        return frame if frame and frame.number > after and not self._stop.is_set() else None

    def _open(self) -> VideoContainer:
        if self._video:
            capture = av.open(self._address)
            capture.streams.video[0].codec_context.thread_type = "AUTO"
            return capture
        options = {"rtsp_transport": "tcp", "fflags": "nobuffer", "flags": "low_delay"}
        # Whole frames on several threads would arrive several frames late.
        capture = av.open(self._address, options=options, timeout=(8.0, 8.0))
        capture.streams.video[0].codec_context.thread_type = "SLICE"
        return capture

    def _read(self) -> None:
        play = number = 0
        wait = 1.0
        while not self._stop.is_set():
            before = number
            try:
                with self._open() as capture:
                    self.connected, wait = True, 1.0
                    # A video stays open and is wound back for each play.
                    while not self._stop.is_set():
                        start = number
                        number = self._play(capture, play, number)
                        play += 1
                        if self._once and number > start:
                            with self._new:
                                self.ended = True
                                self._new.notify_all()
                            return
                        if not self._video or number == start:
                            break
                        capture.seek(0)
            except (FFmpegError, OSError, IndexError) as problem:
                # The address may hold a password, so neither it nor the message is logged.
                log.warning("the camera or video stopped: %s", type(problem).__name__)
            self.connected = False
            if self._video and number == before:
                self.failed = True
                return
            if number == before:
                self._stop.wait(wait)
                wait = min(wait * 2, 15)

    def _play(self, capture: VideoContainer, play: int, number: int) -> int:
        stream = capture.streams.video[0]
        fps = float(stream.average_rate or 25)
        fps = fps if 1 <= fps <= 120 else 25.0
        started = time.monotonic()
        for index, picture in enumerate(capture.decode(stream)):
            if self._video:
                due = started + index / fps
                early = due - time.monotonic()
                if early > 0:
                    self._stop.wait(early)
                elif early < -0.5:
                    # This computer was busy: carry on from here instead of racing to catch up.
                    started -= early
            if self._stop.is_set():
                break
            clock = time.monotonic()
            number += 1
            if not self._wanted.is_set():
                continue
            self._wanted.clear()
            t = index / fps if self._video else clock - started
            frame = Frame(to_image(picture), datetime.now(UTC), clock, t, play, number)
            with self._new:
                self._frame = frame
                self._new.notify_all()
        return number


def to_image(picture: av.VideoFrame) -> Image:
    """The decoded picture in the usual colour order.

    OpenCV's own reader is not used: it brightens the HDR videos of phones until number plates and
    the road turn white, and takes ten times longer.
    """
    kind = picture.format.name
    if kind not in {"yuv420p", "yuvj420p"} or picture.width % 2 or picture.height % 2:
        return picture.to_ndarray(format="bgr24")
    planes = picture.to_ndarray()
    if kind == "yuvj420p" or picture.color_range == ColorRange.JPEG:
        # Cameras that use the full range of brightness: bring it to the range cv2 expects.
        height = picture.height
        planes[:height] = cv2.LUT(planes[:height], _LIGHT)
        planes[height:] = cv2.LUT(planes[height:], _COLOUR)
    return cv2.cvtColor(planes, cv2.COLOR_YUV2BGR_I420)


_LEVELS = np.arange(256)
_LIGHT = np.round(16 + _LEVELS * 219 / 255).astype(np.uint8)
_COLOUR = np.round(128 + (_LEVELS - 128) * 224 / 255).astype(np.uint8)


def read_all(video: Path) -> Iterator[Image]:
    with av.open(str(video)) as capture:
        for picture in capture.decode(video=0):
            yield to_image(picture)


def middle_picture(address: str, *, video: bool) -> Image | None:
    """One picture to draw on: from the middle of a video, or what a camera shows now."""
    try:
        if not video:
            with av.open(address, options={"rtsp_transport": "tcp"}, timeout=(8.0, 8.0)) as live:
                return to_image(next(live.decode(video=0)))
        with av.open(address) as capture:
            if capture.duration:
                capture.seek(capture.duration // 2)
            return to_image(next(capture.decode(video=0)))
    except (FFmpegError, OSError, IndexError, StopIteration):
        return None


def reversed_copy(video: Path, folder: Path, stop: threading.Event) -> Path | None:
    """The same clip played backwards, to test wrong-way detection. Made once.

    None when it was stopped before it was ready.
    """
    out = folder / f"{video.stem}-reversed.mp4"
    if out.exists():
        return out
    folder.mkdir(parents=True, exist_ok=True)
    unfinished = out.with_suffix(".part.mp4")
    with av.open(str(video)) as clip, av.open(str(unfinished), "w") as copy:
        source = clip.streams.video[0]
        source.codec_context.thread_type = "AUTO"
        fps = source.average_rate
        rate = Fraction(fps.numerator, fps.denominator) if fps else Fraction(25)
        width, height = source.width, source.height
        stream = copy.add_stream("libx264", rate=rate)
        coder = stream.codec_context
        coder.width, coder.height = width - width % 2, height - height % 2
        coder.pix_fmt = "yuv420p"
        coder.color_range = source.codec_context.color_range
        # Every picture stands alone, so the finished ones can simply be written in reverse.
        coder.gop_size = 1
        coder.options = {"preset": "ultrafast", "crf": "16"}
        packets = []
        for picture in clip.decode(source):
            if stop.is_set():
                break
            picture.pts = None
            packets += stream.encode(picture)
        packets += stream.encode()
        for index, packet in enumerate(reversed(packets)):
            packet.pts = packet.dts = index
            packet.time_base = 1 / rate
            copy.mux(packet)
    if stop.is_set():
        unfinished.unlink(missing_ok=True)
        return None
    unfinished.replace(out)
    return out
