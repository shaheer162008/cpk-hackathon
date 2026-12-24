"""Pipeline 2: asks Gemini about make, model, colour, damage and decoration.

It looks at one saved crop a vehicle. The number plate and faces are covered first. When Gemini
is down or the free limit is reached, the vehicle stays pending and is tried again later.
"""

import base64
import json
import logging
import threading
import time
from collections.abc import Callable
from itertools import product
from typing import Any

import cv2
import httpx

from app.config import Settings
from app.contracts import CaptureEvent, Details, ServiceState, VehicleType
from app.images import Box, Image, jpeg
from app.models import FaceFinder
from app.store import Store

log = logging.getLogger("pipeline")

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
SPARE_MODEL = "gemini-3.1-flash-lite"
"""Also free, with its own limit. Asked when the chosen model is busy or its limit is reached."""
PROMPT = """This is one vehicle cut out of a road camera picture in Pakistan. A detector \
says it is a {kind}. Describe only that {kind}, also when a motorcycle, a tree or something else \
stands in front of it. If there is no {kind}, describe the vehicle in the middle. Say nothing \
about people.

- make: the manufacturer, such as Suzuki, Toyota, Honda, or null
- model: the model, such as Mehran, Corolla, CD 70, or null
  Common here: Suzuki Mehran (small boxy hatchback with a flat black grille and square lamps, 1989
  to 2019), Alto, Cultus, Bolan, Swift; Toyota Corolla, Hiace; Honda City, Civic, CD 70, CG 125;
  Daihatsu Mira, Move, Cuore; Mitsubishi eK Wagon.
- colour: the main body colour in one or two simple words, or null
- damage: visible dents, scratches, rust or broken parts, a few words each; empty if none
- decoration: stickers, truck art, writing, flags, accessories, a few words each; empty if none
- certainty: how sure you are of make, model and colour together

Use null when the picture does not show it. Do not guess. Blurred areas were covered on purpose:
do not mention them."""
SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "make": {"type": "STRING", "nullable": True},
        "model": {"type": "STRING", "nullable": True},
        "colour": {"type": "STRING", "nullable": True},
        "damage": {"type": "ARRAY", "items": {"type": "STRING"}},
        "decoration": {"type": "ARRAY", "items": {"type": "STRING"}},
        "certainty": {"type": "STRING", "enum": ["high", "medium", "low"]},
    },
    "required": ["make", "model", "colour", "damage", "decoration", "certainty"],
}
KINDS = {
    VehicleType.CAR: "car",
    VehicleType.TWO_WHEELER: "motorcycle",
    VehicleType.THREE_WHEELER: "rickshaw",
    VehicleType.HTV: "bus or truck",
    VehicleType.VAN: "van",
    VehicleType.PICKUP: "pickup",
    VehicleType.EMERGENCY: "emergency vehicle",
}


class Unavailable(Exception):
    """Gemini cannot answer now. The message can be shown to the operator."""


def cover(image: Image, plate: Box | None, faces: list[Box]) -> Image:
    """Blur the number plate and any face, so neither leaves this computer."""
    out = image.copy()
    areas = [*faces, plate] if plate else faces
    height, width = image.shape[:2]
    for x1, y1, x2, y2 in areas:
        dx, dy = int((x2 - x1) * 0.15) + 2, int((y2 - y1) * 0.15) + 2
        x1, y1 = max(0, x1 - dx), max(0, y1 - dy)
        x2, y2 = min(width, x2 + dx), min(height, y2 + dy)
        part = out[y1:y2, x1:x2]
        if part.size:
            tiny = cv2.resize(part, (4, 3), interpolation=cv2.INTER_AREA)
            out[y1:y2, x1:x2] = cv2.resize(tiny, (x2 - x1, y2 - y1))
    return out


class Gemini:
    def __init__(self, keys: list[str], model: str) -> None:
        self._keys = keys
        self._models = list(dict.fromkeys([model, SPARE_MODEL]))
        self._http = httpx.Client(timeout=60)

    def describe(self, image: Image, kind: VehicleType) -> Details:
        body = {
            "contents": [
                {
                    "parts": [
                        {"text": PROMPT.format(kind=KINDS[kind])},
                        {
                            "inline_data": {
                                "mime_type": "image/jpeg",
                                "data": base64.b64encode(jpeg(image, 90)).decode(),
                            }
                        },
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
                "responseSchema": SCHEMA,
            },
        }
        return _parse(self._ask(body))

    def _ask(self, body: dict[str, Any]) -> dict[str, Any]:
        """Try the first key, then the second, then both with the spare model."""
        reason = "No Gemini key is set"
        for model, key in product(self._models, self._keys):
            try:
                answer = self._http.post(
                    URL.format(model=model), headers={"x-goog-api-key": key}, json=body
                )
            except httpx.HTTPError:
                reason = "No connection to Gemini"
                continue
            if answer.status_code == 200:
                return answer.json()
            reason = {
                400: "Gemini refused the request",
                403: "The Gemini key was refused",
                404: f"Gemini has no model named {model}",
                429: "The free Gemini limit is reached",
                503: "Gemini is busy",
            }.get(answer.status_code, f"Gemini answered with error {answer.status_code}")
        raise Unavailable(reason)


def _parse(answer: dict[str, Any]) -> Details:
    try:
        parts = answer["candidates"][0]["content"]["parts"]
        said = json.loads("".join(p.get("text", "") for p in parts if not p.get("thought")))
    except (KeyError, IndexError, ValueError):
        return Details(status="failed")

    def text(name: str) -> str | None:
        value = str(said.get(name) or "").strip()
        return value[:60] if value and value.lower() not in {"null", "unknown", "none"} else None

    def listed(name: str) -> list[str]:
        return [str(v).strip()[:120] for v in said.get(name) or [] if str(v).strip()][:6]

    certainty = said.get("certainty")
    return Details(
        status="done",
        make=text("make"),
        model=text("model"),
        colour=text("colour"),
        damage=listed("damage"),
        decoration=listed("decoration"),
        certainty=certainty if certainty in {"high", "medium", "low"} else None,
    )


FindPlate = Callable[[Image], Box | None]


class DetailsWorker:
    """Works through finished vehicles one at a time, newest first."""

    def __init__(
        self,
        settings: Settings,
        store: Store,
        find_plate: FindPlate,
        on_saved: Callable[[CaptureEvent], None],
        on_state: Callable[[ServiceState, str | None], None],
    ) -> None:
        keys = [k for k in (settings.gemini_api_1, settings.gemini_api_2) if k]
        self.enabled = bool(keys)
        self._gemini = Gemini(keys, settings.gemini_model)
        self._store = store
        self._find_plate = find_plate
        self._faces: FaceFinder | None = None
        self._models = settings.models_dir
        self._on_saved = on_saved
        self._on_state = on_state
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="details", daemon=True)

    def start(self) -> None:
        if self.enabled:
            self._on_state("ready", None)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        pause = 5.0
        while not self._stop.is_set():
            waiting = self._store.waiting_for_details(1)
            if not waiting:
                self._stop.wait(2)
                continue
            started = time.monotonic()
            try:
                self._describe(waiting[0])
                self._on_state("running", None)
                pause = 5.0
                # The free limit is counted by the minute.
                self._stop.wait(max(0.0, 4.5 - (time.monotonic() - started)))
            except Unavailable as problem:
                log.warning("vehicle details: %s", problem)
                self._on_state("error", str(problem))
                self._stop.wait(pause)
                pause = min(pause * 2, 300)
            except Exception:
                log.exception("vehicle details failed")
                self._finish(waiting[0], Details(status="failed"))

    def _describe(self, event: CaptureEvent) -> None:
        image = cv2.imread(str(self._store.images / event.images.vehicle))
        if image is None:
            self._finish(event, Details(status="failed"))
            return
        self._faces = self._faces or FaceFinder(self._models)
        covered = cover(image, self._find_plate(image), self._faces.find(image))
        self._finish(event, self._gemini.describe(covered, event.vehicle_type))

    def _finish(self, event: CaptureEvent, details: Details) -> None:
        saved = self._store.save_details(event.event_id, details)
        if saved:
            self._on_saved(saved)
