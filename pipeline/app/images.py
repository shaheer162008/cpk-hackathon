"""Picks the clearest view of a vehicle and draws the annotated pictures."""

from dataclasses import dataclass

import cv2
import numpy as np

from app.plates import PlatePicture, Read

Image = np.ndarray
Box = tuple[int, int, int, int]
WHITE = (255, 255, 255)
NO_IMAGE = np.empty((0, 0, 3), np.uint8)


@dataclass(frozen=True)
class PlateRead:
    box: Box
    """Inside the vehicle crop."""
    read: Read
    confidence: float
    """How sure the detector is that this is a plate."""
    picture: PlatePicture


@dataclass(frozen=True)
class VehicleShot:
    frame: Image
    box: Box
    score: float
    cut_off: bool = False
    """The vehicle touches the edge of the picture, so part of it may be missing."""


@dataclass(frozen=True)
class PlateShot:
    vehicle: Image
    read: PlateRead
    score: float


def crop(image: Image, box: Box, pad: float = 0.0) -> Image:
    height, width = image.shape[:2]
    x1, y1, x2, y2 = box
    dx, dy = int((x2 - x1) * pad), int((y2 - y1) * pad)
    return image[max(0, y1 - dy) : min(height, y2 + dy), max(0, x1 - dx) : min(width, x2 + dx)]


def sharpness(image: Image) -> float:
    """Higher is sharper. Measured at a fixed width so near and far vehicles compare fairly."""
    if image.size == 0:
        return 0.0
    scale = 160 / image.shape[1]
    small = cv2.resize(image, (160, max(1, int(image.shape[0] * scale))))
    return float(cv2.Laplacian(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var())


def cut_off(frame: Image, box: Box) -> bool:
    height, width = frame.shape[:2]
    x1, y1, x2, y2 = box
    return x1 <= 2 or y1 <= 2 or x2 >= width - 3 or y2 >= height - 3


def clarity(frame: Image, box: Box, confidence: float) -> float:
    """Score of a view: large, sharp, certain and fully inside the picture is best."""
    height, width = frame.shape[:2]
    x1, y1, x2, y2 = box
    area = (x2 - x1) * (y2 - y1) / (width * height)
    sharp = min(sharpness(crop(frame, box)), 1000.0) / 1000
    return area**0.5 * (0.3 + sharp) * confidence * (0.3 if cut_off(frame, box) else 1.0)


def _label(image: Image, text: str, x: int, y: int, color: tuple[int, int, int]) -> None:
    scale = max(0.5, image.shape[1] / 1600)
    thickness = max(1, round(scale * 2))
    (w, h), base = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, thickness)
    x = max(0, min(x, image.shape[1] - w - 8))
    top = y - h - base - 6 if y - h - base - 6 >= 0 else y
    cv2.rectangle(image, (x, top), (x + w + 8, top + h + base + 6), color, -1)
    cv2.putText(
        image, text, (x + 4, top + h + 3), cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), thickness
    )


def outline(image: Image, box: Box, label: str) -> None:
    """Draw a box and label on image itself. White with a dark edge shows on any background."""
    x1, y1, x2, y2 = box
    line = max(2, image.shape[1] // 640)
    cv2.rectangle(image, (x1, y1), (x2, y2), (0, 0, 0), line + 2)
    cv2.rectangle(image, (x1, y1), (x2, y2), WHITE, line)
    if label:
        _label(image, label, x1, y1, WHITE)


def annotate(image: Image, box: Box, label: str) -> Image:
    out = image.copy()
    outline(out, box, label)
    return out


def clear_plate(shot: PlateShot, width: int = 480) -> Image:
    """The plate alone, enlarged. Enlarging adds no detail that the camera did not see."""
    plate = crop(shot.vehicle, shot.read.box, pad=0.08)
    scale = max(1.0, width / plate.shape[1])
    return cv2.resize(plate, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)


def jpeg(image: Image, quality: int = 88) -> bytes:
    ok, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError("could not encode image")
    return data.tobytes()


def main_colour(
    image: Image, box: Box, kind: str, rider: Box | None = None
) -> tuple[float, float, float]:
    """The usual colour below the windows, where most of a vehicle is paint.

    Most of a motorcycle's box is road, so its colour is that of the rider's clothes.

    The numbers are not red, green and blue. Hue counts more than brightness in them, because
    shade and haze change the brightness of the same vehicle.
    """
    if kind == "person":
        rider = box
    x1, y1, x2, y2 = rider or box
    width, height = x2 - x1, y2 - y1
    if rider:
        # The chest: below the head, above the hands. The legs may be hidden.
        height = max(height, int(width / 0.45))
        top, bottom, side = y1 + int(0.24 * height), y1 + int(0.45 * height), int(0.3 * width)
    elif kind == "bike":
        top, bottom, side = max(0, y1 - int(0.35 * height)), y1, width // 4
    else:
        top, bottom, side = y1 + int(0.4 * height), y2 - int(0.15 * height), width // 10
    body = image[top:bottom:2, x1 + side : x2 - side : 2]
    if not body.size:
        return 0.0, 0.0, 0.0
    paint = np.median(body.reshape(-1, 3), axis=0).astype(np.float32) / 255
    light, green_red, blue_yellow = cv2.cvtColor(paint[None, None], cv2.COLOR_BGR2LAB)[0, 0]
    return 2.5 * float(light), 7 * float(green_red), 7 * float(blue_yellow)
