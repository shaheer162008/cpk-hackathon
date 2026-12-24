"""The pretrained models: vehicles, their category, and number plates."""

import json
import logging
import math
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from app.combine import combine, cut_plate
from app.contracts import VehicleType
from app.images import Box, Image, PlateRead, crop
from app.names import NOT_A_VEHICLE
from app.plates import PlatePicture, Read, normalize
from app.tracking import Detection, covered

log = logging.getLogger("pipeline")

FRAME_SIZE = (384, 640)
"""Height and width given to the detector. It fits a 16:9 picture."""
COCO = {0: "person", 1: "bike", 2: "car", 3: "bike", 5: "bus", 7: "truck"}
GROUPS = {"person": 2, "bike": 1}
"""Boxes of different groups may lie on each other. Every other kind is one group, 0."""
# A larger model finds more, but only a graphics card runs it fast enough for live video.
DETECTOR = {"cpu": "yolo26n", "intel": "yolo26s", "cuda": "yolo26m"}
MIN_CONFIDENCE = 0.12
MIN_PERSON_CONFIDENCE = 0.3
PLATE_DETECTOR = "yolo-v9-t-384-license-plate-end2end"
MIN_PLATE_CONFIDENCE = 0.3
PLATE_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ_"
PLATE_PICTURE = (128, 64)
"""Width and height that the readers were trained on."""
PLATE_READERS = ("cct-s-v2-global-model", "cct-xs-v2-global-model")
FACE_MODEL = "face_detection_yunet_2023mar.onnx"
TYPE_MODEL = ("ViT-B-32", "laion2b_s34b_b79k")
THREE_WHEELER_WEIGHTS = Path(__file__).with_name("three_wheeler.npy")
"""Learned from pictures by train_three_wheeler.py."""

# What the category model compares each picture with. Several wordings a category.
TYPE_PROMPTS: dict[VehicleType, list[str]] = {
    VehicleType.CAR: [
        "a car",
        "a sedan car",
        "a small hatchback car",
        "a Suzuki Mehran or Alto car",
        "a tall boxy kei car such as a Wagon R, Daihatsu Move or Mitsubishi eK",
        "an SUV",
    ],
    VehicleType.VAN: [
        "a van",
        "a minibus van with a high roof",
        "a Toyota Hiace van",
        "a Suzuki Bolan carry van",
        "a cargo van",
    ],
    VehicleType.PICKUP: ["a pickup truck with an open bed", "a small loading pickup"],
    VehicleType.HTV: [
        "a big bus",
        "a heavy truck",
        "a decorated Pakistani truck",
        "a trailer truck",
    ],
    VehicleType.THREE_WHEELER: [
        "an auto rickshaw",
        "the front of a tuk-tuk",
        "a three-wheeled rickshaw",
        "a Qingqi motorcycle rickshaw",
        "a loader rickshaw",
        "a black and yellow auto rickshaw with one round headlight",
        "the front of an auto rickshaw with a single small front wheel",
        "a rickshaw",
        "a dark auto rickshaw with a yellow stripe",
        "an auto rickshaw on a road in Karachi",
        "an auto rickshaw with a passenger cabin and one front wheel",
        "a Bajaj or Piaggio three-wheeler taxi",
        "a small three-wheeled taxi",
        "the front of a three-wheeled auto rickshaw with a windscreen",
        "a green CNG auto rickshaw",
    ],
    VehicleType.EMERGENCY: [
        "an ambulance with emergency lights",
        "a police car with a light bar",
        "a red fire engine",
    ],
}
NOT_VEHICLES = [
    "a wooden pushcart",
    "a fruit seller's cart",
    "a donkey cart",
    "a person walking",
    "an empty road",
    "a tree",
]


def device() -> str:
    """The fastest thing this computer has: an NVIDIA card, Intel graphics, or the processor."""
    import torch

    if torch.cuda.is_available():
        return "cuda"
    import openvino as ov

    return "intel" if any(d.startswith("GPU") for d in ov.Core().available_devices) else "cpu"


def compile_model(path: Path, prefer_graphics: bool = True) -> Any:
    """Load an OpenVINO model on the Intel graphics when that works, else on the processor."""
    import openvino as ov

    core = ov.Core()
    # Preparing a model for the graphics takes about 30 seconds the first time only.
    core.set_property({"CACHE_DIR": str(path.parent / "cache")})
    config = {"PERFORMANCE_HINT": "LATENCY"}
    if prefer_graphics and any(d.startswith("GPU") for d in core.available_devices):
        try:
            model = core.compile_model(path, "GPU", config)
            model(np.zeros(tuple(model.inputs[0].shape), np.float32))
            return model
        except RuntimeError:
            log.warning("%s does not run on the graphics card, using the processor", path.name)
    return core.compile_model(path, "CPU", config)


class VehicleDetector:
    """Finds the vehicles in one frame, and the people, who tell motorcycles apart."""

    def __init__(self, models: Path) -> None:
        self.device = device()
        self.name = DETECTOR[self.device]
        if self.device == "cuda":
            from ultralytics import YOLO  # pyright: ignore[reportPrivateImportUsage]

            self._yolo = YOLO(models / f"{self.name}.pt", task="detect")
        else:
            path = models / f"{self.name}_openvino_model" / f"{self.name}.xml"
            self._model = compile_model(path)

    def find(self, frame: Image) -> list[Detection]:
        rows = self._cuda(frame) if self.device == "cuda" else self._openvino(frame)
        found = []
        for x1, y1, x2, y2, confidence, kind in rows:
            if kind not in COCO or x2 - x1 <= 8 or y2 - y1 <= 8:
                continue
            needed = MIN_CONFIDENCE if kind else MIN_PERSON_CONFIDENCE
            if confidence >= needed:
                box = (int(x1), int(y1), int(x2), int(y2))
                found.append(Detection(COCO[int(kind)], float(confidence), box))
        return found

    def _cuda(self, frame: Image) -> list[list[float]]:
        result: Any = self._yolo.predict(
            frame,
            imgsz=list(FRAME_SIZE),
            conf=MIN_CONFIDENCE,
            classes=list(COCO),
            device=0,
            verbose=False,
        )
        result = result[0]
        return [] if result.boxes is None else result.boxes.data.tolist()

    def _openvino(self, frame: Image) -> list[list[float]]:
        """Fit the frame into the model's size, keeping its shape, and scale the boxes back."""
        height, width = frame.shape[:2]
        scale = min(FRAME_SIZE[0] / height, FRAME_SIZE[1] / width)
        w, h = round(width * scale), round(height * scale)
        left, top = (FRAME_SIZE[1] - w) // 2, (FRAME_SIZE[0] - h) // 2
        canvas = np.full((*FRAME_SIZE, 3), 114, np.uint8)
        canvas[top : top + h, left : left + w] = cv2.resize(frame, (w, h))
        x = canvas[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255
        # One column a candidate: box middle and size, then the score of each of 80 classes.
        found = self._model(x)[0][0]
        kinds = np.array(list(COCO))
        scores = found[4 + kinds]
        best = scores.argmax(0)
        confidence = scores.max(0)
        keep = confidence >= MIN_CONFIDENCE
        cx, cy, bw, bh = found[:4, keep]
        x1 = ((cx - bw / 2 - left) / scale).clip(0, width)
        y1 = ((cy - bh / 2 - top) / scale).clip(0, height)
        x2 = ((cx + bw / 2 - left) / scale).clip(0, width)
        y2 = ((cy + bh / 2 - top) / scale).clip(0, height)
        rows = np.stack([x1, y1, x2, y2, confidence[keep], kinds[best[keep]]], 1)
        # Many candidates cover the same vehicle: keep the best one of each.
        boxes = np.stack([x1, y1, x2 - x1, y2 - y1], 1).tolist()
        group = [GROUPS.get(COCO[int(k)], 0) for k in rows[:, 5]]
        chosen = cv2.dnn.NMSBoxesBatched(boxes, rows[:, 4].tolist(), group, MIN_CONFIDENCE, 0.6)
        return rows[np.array(chosen, int).reshape(-1)].tolist()


class TypeClassifier:
    """Tells apart what the detector cannot: van, pickup, rickshaw, emergency vehicle."""

    def __init__(self, models: Path) -> None:
        folder = models / "vehicle-type"
        self._labels: list[str] = json.loads((folder / "labels.json").read_text("utf-8"))
        self._text = np.load(folder / "text.npy")
        self._three_wheeler = np.load(THREE_WHEELER_WEIGHTS)
        self._model = compile_model(folder / "image.xml")
        self._one_at_a_time = threading.Lock()

    def describe(self, vehicle: Image) -> np.ndarray:
        """What the picture shows, as 512 numbers."""
        height, width = vehicle.shape[:2]
        side = max(height, width)
        square = np.full((side, side, 3), 127, np.uint8)
        top, left = (side - height) // 2, (side - width) // 2
        square[top : top + height, left : left + width] = vehicle
        rgb = cv2.cvtColor(cv2.resize(square, (224, 224), interpolation=cv2.INTER_AREA), 4)
        mean = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)
        std = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)
        x = ((rgb.astype(np.float32) / 255 - mean) / std).transpose(2, 0, 1)[None]
        with self._one_at_a_time:
            image = self._model(x)[0][0].copy()
        return image / np.linalg.norm(image)

    def scores(self, vehicle: Image) -> dict[str, float]:
        """Share of each category, and of "none" for anything that is not a vehicle."""
        image = self.describe(vehicle)
        logits = 100 * self._text @ image
        shares = np.exp(logits - logits.max())
        shares /= shares.sum()
        out: dict[str, float] = {}
        for label, share in zip(self._labels, shares, strict=True):
            out[label] = out.get(label, 0.0) + float(share)
        # Words alone take many trucks for rickshaws, so what was learned from pictures decides that
        # one. The words still decide between the others, and what is not a vehicle at all.
        three, none = VehicleType.THREE_WHEELER.value, out.pop(NOT_A_VEHICLE)
        evidence = float(image @ self._three_wheeler[:-1] + self._three_wheeler[-1])
        learned = 1 / (1 + math.exp(-evidence))
        others = max(sum(out.values()) - out[three], 1e-6)
        rest = 1 - none
        out = {label: rest * (1 - learned) * share / others for label, share in out.items()}
        return out | {three: rest * learned, NOT_A_VEHICLE: none}


class FaceFinder:
    """Finds faces only to blur them, before a picture is sent to Gemini. Nothing is recognised."""

    def __init__(self, models: Path) -> None:
        self._model = cv2.FaceDetectorYN.create(str(models / FACE_MODEL), "", (320, 320), 0.4)

    def find(self, image: Image) -> list[Box]:
        # Faces are small in these pictures, so look at an enlarged copy.
        scale = min(4.0, 960 / max(image.shape[:2]))
        large = cv2.resize(image, None, fx=scale, fy=scale)
        self._model.setInputSize((large.shape[1], large.shape[0]))
        found = self._model.detect(large)[1]
        boxes = [] if found is None else (found[:, :4] / scale).astype(int).tolist()
        return [(x, y, x + w, y + h) for x, y, w, h in boxes]


class PlateText:
    """Reads a plate with two different models and takes the average of what they see.

    They rarely make the same mistake, so a character that only one of them believes in gets a
    low score.
    """

    def __init__(self, folder: Path, prefer_graphics: bool) -> None:
        large, small = PLATE_READERS
        self._readers = [
            compile_model(folder / f"{large}.xml", prefer_graphics),
            # So small that sending it to the graphics takes longer than the work itself.
            compile_model(folder / f"{small}.xml", prefer_graphics=False),
        ]

    def read(self, plate: Image) -> tuple[str, tuple[float, ...]]:
        """The text and the score of each character."""
        rgb = cv2.cvtColor(plate, cv2.COLOR_BGR2RGB)
        image = cv2.resize(rgb, PLATE_PICTURE, interpolation=cv2.INTER_LINEAR)[None]
        # One row a character, one column a letter of the alphabet. "_" is an empty place.
        shares = np.mean([reader(image)[0][0] for reader in self._readers], axis=0)
        found = [(normalize(PLATE_ALPHABET[int(row.argmax())]), float(row.max())) for row in shares]
        found = [(c, share) for c, share in found if c]
        return "".join(c for c, _ in found), tuple(share for _, share in found)


class PlateModels:
    """Safe to share between threads: one check at a time."""

    def __init__(self, models: Path, prefer_graphics: bool = True) -> None:
        folder = models / "plates"
        self._detector = compile_model(folder / f"{PLATE_DETECTOR}.xml", prefer_graphics)
        self._reader = PlateText(folder, prefer_graphics)
        self._one_at_a_time = threading.Lock()

    def wake(self, blank: Image) -> None:
        with self._one_at_a_time:
            self._find(blank, ())
            self._reader.read(blank)

    def read(self, vehicle: Image, nearer: Sequence[Box] = ()) -> PlateRead | None:
        """The plate in a picture of one vehicle, or None when there is no plate.

        `nearer` are the places of vehicles in front of it, whose plates are not its own.
        """
        with self._one_at_a_time:
            found = self._find(vehicle, nearer)
            if found is None:
                return None
            box, confidence = found
            text, chars = self._reader.read(crop(vehicle, box, pad=0.03))
        width = box[2] - box[0]
        picture = PlatePicture(cut_plate(vehicle, box), width * confidence)
        return PlateRead(box, Read(text, chars or (0.0,), width), confidence, picture)

    def read_together(self, pictures: Sequence[PlatePicture]) -> Read | None:
        """What several pictures of the same plate say when they are laid over each other."""
        clearer = combine([picture.image for picture in pictures])
        if clearer is None:
            return None
        with self._one_at_a_time:
            text, chars = self._reader.read(clearer)
        return Read(text, chars or (0.0,), clearer.shape[1])

    def _find(self, vehicle: Image, nearer: Sequence[Box]) -> tuple[Box, float] | None:
        height, width = vehicle.shape[:2]
        side = self._detector.inputs[0].shape[2]
        scale = side / max(height, width)
        w, h = round(width * scale), round(height * scale)
        left, top = (side - w) // 2, (side - h) // 2
        canvas = np.full((side, side, 3), 114, np.uint8)
        canvas[top : top + h, left : left + w] = cv2.resize(vehicle, (w, h))
        x = canvas[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255
        # One row a plate: picture, corners, class, score.
        found: list[tuple[Box, float]] = []
        for _, px1, py1, px2, py2, _, score in self._detector(x)[0].reshape(-1, 7).tolist():
            x1, y1 = max(0, int((px1 - left) / scale)), max(0, int((py1 - top) / scale))
            x2, y2 = min(width, int((px2 - left) / scale)), min(height, int((py2 - top) / scale))
            if score < MIN_PLATE_CONFIDENCE or x2 - x1 < 8 or y2 - y1 < 4:
                continue
            if not any(covered((x1, y1, x2, y2), other) > 0.6 for other in nearer):
                found.append(((x1, y1, x2, y2), score))
        return max(found, key=lambda f: f[1], default=None)
