"""Pipeline 2: asks Gemini about make, model, colour, damage and decoration.

It looks at one saved crop a vehicle. The number plate and faces are covered first. When Gemini
is down or the free limit is reached, the vehicle stays pending and is tried again later.
"""

import base64
import json
import logging
import threading
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import chain, product
from pathlib import Path
from typing import Any

import cv2
import httpx

from app.config import Settings
from app.contracts import CaptureEvent, Details, ServiceState, VehicleType
from app.images import Box, Image, crop, jpeg
from app.models import FaceFinder
from app.store import Store

log = logging.getLogger("pipeline")

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
SPARE_MODEL = "gemini-3.1-flash-lite"
"""Also free, with its own limit. Asked when the chosen model is busy or its limit is reached."""
PROMPT = """This is one vehicle cut out of a road camera picture. A detector \
says it is a {kind}. Describe only that {kind}, also when a motorcycle, a tree or something else \
stands in front of it. If there is no {kind}, describe the vehicle in the middle. Say nothing \
about people.

Never guess. An operator acts on what you say, so null is better than a wrong name.

- make: the manufacturer, only when its badge or its shape shows it, or null
- model: only when the lamps, the grille and the body fit this model and no similar one, or null
  Common in Pakistan: Suzuki Mehran (small boxy hatchback with a flat black grille and square
  lamps, 1989 to 2019), Alto, Cultus, Bolan, Swift; Toyota Corolla, Hiace; Honda City, Civic,
  CD 70, CG 125; Daihatsu Mira, Move, Cuore; Mitsubishi eK Wagon.
- colour: the main body colour in one or two simple words, or null
- damage: dents, scratches, rust and broken or missing parts, each with its place. A part that
  only looks unusual is not damage
- decoration: what the owner has added, each with its place: every sticker, every piece of
  writing, truck art, flags, painted stripes, roof racks. Give each separate one its own item, from
  the roof down, such as "Arabic calligraphy on the roof" or "Writing on the windscreen banner",
  without the words themselves. Not parts from the factory such as the tank graphics of a
  motorcycle, badges, chrome, bumpers, window visors, bags, papers or the number plate
- box_2d: tight around that one item, as [ymin, xmin, ymax, xmax] from 0 to 1000
- clear: true only when the item is seen well enough to be certain of it
- certainty: how sure you are of make, model and colour together

Empty lists when there is nothing. Blurred areas were covered on purpose: do not mention them."""
LOOK_AGAIN = """Each picture is a close-up from a road camera, enlarged and sometimes a little \
beside what it should show. For each one, in order:

- seen: whether you can clearly see this in it. False when in doubt, when it shows something \
else, or when it is half outside the picture
- words: all the letters that can be read on it, as written, or null. Letters of one word can \
differ, bright in the sun and pale in the shade, so look left and right of the bright ones for \
the whole word. Give Urdu and Arabic in Latin \
letters, such as "Masha Allah" or "Ya Ali", only when the shapes of the letters show it. Null \
when you would have to guess
- box_2d: tight around it in its own picture, as [ymin, xmin, ymax, xmax] from 0 to 1000

"""
MARKS = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "properties": {
            "what": {"type": "STRING"},
            "box_2d": {"type": "ARRAY", "items": {"type": "INTEGER"}},
            "clear": {"type": "BOOLEAN"},
        },
        "required": ["what", "box_2d", "clear"],
    },
}
SEEN = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "properties": {
            "seen": {"type": "BOOLEAN"},
            "words": {"type": "STRING", "nullable": True},
            "box_2d": {"type": "ARRAY", "items": {"type": "INTEGER"}},
        },
        "required": ["seen", "words", "box_2d"],
    },
}
SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "make": {"type": "STRING", "nullable": True},
        "model": {"type": "STRING", "nullable": True},
        "colour": {"type": "STRING", "nullable": True},
        "damage": MARKS,
        "decoration": MARKS,
        "certainty": {"type": "STRING", "enum": ["high", "medium", "low"]},
    },
    "required": ["make", "model", "colour", "damage", "decoration", "certainty"],
}
CLEAR_SIDE = 150
"""Pixels. In a smaller picture every boxy white car was called a Suzuki Mehran, so the make and
model are not taken from one."""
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


CLOSE = (0.2, 0.3, 14)
ROOMS = [(0.45, 1.8, 48), (0.15, 2.5, 40), (0.8, 4.0, 50), (0.6, 2.5, 50), (0.45, 3.0, 45)]
"""How much of the vehicle is around an item: shares of its width and height, and at least so many
pixels. Words are read much better with some room, and each reading gets another picture."""


def around(image: Image, area: list[int], room: tuple[float, float, int] = CLOSE) -> Box | None:
    """The place of an item in pixels, with some of what is around it, or None when `area` cannot
    be right. Areas are [top, left, bottom, right] from 0 to 1000, as Gemini gives them."""
    if len(area) != 4:
        return None
    height, width = image.shape[:2]
    y1, x1, y2, x2 = (min(max(v, 0), 1000) / 1000 for v in area)
    wide, high = (x2 - x1) * width, (y2 - y1) * height
    if wide < 8 or high < 6 or (x2 - x1) * (y2 - y1) > 0.6:
        return None
    dx, dy = max(wide * room[0], room[2]), max(high * room[1], room[2])
    left, top = max(0, int(x1 * width - dx)), max(0, int(y1 * height - dy))
    return left, top, min(width, int(x2 * width + dx)), min(height, int(y2 * height + dy))


def close_up(image: Image, box: Box) -> Image:
    """This part of the picture, enlarged like the plate."""
    part = crop(image, box)
    scale = max(1.0, 900 / part.shape[1])
    return cv2.resize(part, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)


def readable(image: Image) -> Image:
    """More contrast, so that letters in the shade can be read as well."""
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    lab[..., 0] = cv2.createCLAHE(3.0, (4, 4)).apply(lab[..., 0])
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)


@dataclass
class Mark:
    """A damage or decoration, before a second look at it."""

    what: str
    area: list[int]
    damage: bool


@dataclass
class Look:
    """What a second look at one mark said."""

    seen: bool = False
    words: str | None = None
    area: list[int] = field(default_factory=list)


@dataclass
class Described:
    details: Details
    marks: list[Mark]


class Gemini:
    def __init__(self, keys: list[str], model: str) -> None:
        self._keys = keys
        self._models = list(dict.fromkeys([model, SPARE_MODEL]))
        self._http = httpx.Client(timeout=60)

    def describe(self, image: Image, kind: VehicleType) -> Described:
        body = {
            "contents": [
                {
                    "parts": [
                        {"text": PROMPT.format(kind=KINDS[kind])},
                        _picture(image),
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
                "responseSchema": SCHEMA,
            },
        }
        return _parse(self._ask(body), small=min(image.shape[:2]) < CLEAR_SIDE)

    def confirm(self, image: Image, marks: list[Mark]) -> list[tuple[Mark, str, Image]]:
        """The marks that most looks at them confirm, each with its full text and a close-up.

        Each is looked at twice, with other surroundings, and more often when it has words or the
        looks differ.
        """
        looks: list[list[Look]] = [[] for _ in marks]
        parts: dict[int, Image] = {}
        for turn in range(len(ROOMS)):
            open_ = [i for i, said in enumerate(looks) if turn < 2 or not _settled(said)]
            # A picture alone is read best, so what carries words is asked by itself.
            alone = [i for i in open_ if any(look.words for look in looks[i])]
            groups = [[i] for i in alone] + [[i for i in open_ if i not in alone]]
            answers = [self._look(image, [(i, marks[i]) for i in g], turn) for g in groups]
            for i, look, box in chain.from_iterable(answers):
                place = around(crop(image, box), look.area)
                looks[i].append(look if place else Look())
                if look.seen and place:
                    parts.setdefault(i, close_up(crop(image, box), place))
        out = []
        for i, part in parts.items():
            seen = [look for look in looks[i] if look.seen]
            if len(seen) * 2 <= len(looks[i]):
                continue
            what = marks[i].what
            if any(look.words for look in seen):
                words = _agreed([look.words or "" for look in seen])
                what = f'{what}: "{words}"' if words else f"{what}, words not confirmed"
            out.append((marks[i], what, part))
        return sorted(out, key=lambda kept: marks.index(kept[0]))

    def _look(
        self, image: Image, marks: list[tuple[int, Mark]], turn: int
    ) -> list[tuple[int, Look, Box]]:
        found = [
            (i, mark, box) for i, mark in marks if (box := around(image, mark.area, ROOMS[turn]))
        ]
        if not found:
            return []
        looks = self._look_again([(mark.what, close_up(image, box)) for _, mark, box in found])
        return [(i, look, box) for (i, _, box), look in zip(found, looks, strict=True)]

    def _look_again(self, parts: list[tuple[str, Image]]) -> list[Look]:
        """Whether each close-up really shows its item, where, and the words on it.

        The first look sometimes sees too much, and it reads small letters wrongly.
        """
        names = "\n".join(f"{i}. {what}" for i, (what, _) in enumerate(parts, 1))
        answer = self._ask(
            {
                "contents": [
                    {
                        "parts": [
                            {"text": LOOK_AGAIN + names},
                            *(_picture(readable(p)) for _, p in parts),
                        ]
                    }
                ],
                "generationConfig": {
                    "temperature": 0,
                    "responseMimeType": "application/json",
                    "responseSchema": SEEN,
                },
            }
        )
        said = _said(answer)
        if not isinstance(said, list) or len(said) != len(parts):
            return [Look()] * len(parts)
        return [
            Look(one.get("seen") is True, _text(one.get("words"), 80), one.get("box_2d") or [])
            for one in said
        ]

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


def _picture(image: Image) -> dict[str, Any]:
    data = base64.b64encode(jpeg(image, 90)).decode()
    return {"inline_data": {"mime_type": "image/jpeg", "data": data}}


def _said(answer: dict[str, Any]) -> Any:
    """The JSON in an answer, or None."""
    try:
        parts = answer["candidates"][0]["content"]["parts"]
        return json.loads("".join(p.get("text", "") for p in parts if not p.get("thought")))
    except (KeyError, IndexError, ValueError):
        return None


def _settled(looks: list[Look]) -> bool:
    """Another look is not needed. Pale words are often missed, so words get every look."""
    return len({look.seen for look in looks}) < 2 and not any(look.words for look in looks)


def _agreed(readings: list[str]) -> str | None:
    """The words that stand in at least two readings, whatever their case."""
    votes = Counter(w for r in readings for w in {_plain(word) for word in r.split()} if w)
    kept = [[w for w in reading.split() if votes[_plain(w)] > 1] for reading in readings]
    return " ".join(max(kept, key=lambda words: sum(votes[_plain(w)] for w in words))) or None


def _plain(word: str) -> str:
    return "".join(c for c in word.upper() if c.isalnum())


def _text(value: object, most: int = 60) -> str | None:
    text = " ".join(str(value or "").split())
    return text[:most] if text and text.lower() not in {"null", "unknown", "none"} else None


def _parse(answer: dict[str, Any], small: bool = False) -> Described:
    said = _said(answer)
    if not isinstance(said, dict):
        return Described(Details(status="failed"), [])
    certainty = said.get("certainty")
    sure = not small and certainty in {"high", "medium"}
    details = Details(
        status="done",
        make=_text(said.get("make")) if sure else None,
        # Models look alike, so a model needs more than a make.
        model=_text(said.get("model")) if sure and certainty == "high" else None,
        colour=_text(said.get("colour")),
        certainty=certainty if certainty in {"high", "medium", "low"} else None,
    )
    marks = [
        Mark(what, mark.get("box_2d") or [], damage=name == "damage")
        for name in ("damage", "decoration")
        for mark in (said.get(name) or [])[:8]
        if mark.get("clear") is True and (what := _text(mark.get("what"), 100))
    ]
    return Described(details, marks)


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
        said = self._gemini.describe(covered, event.vehicle_type)
        details = said.details
        folder = Path(event.images.vehicle).parent
        for number, (mark, what, part) in enumerate(self._gemini.confirm(covered, said.marks)):
            if what in details.pictures:
                continue
            path = folder / f"mark-{number}-{time.time_ns() // 1_000_000:x}.jpg"
            (self._store.images / path).write_bytes(jpeg(part))
            details.pictures[what] = path.as_posix()
            (details.damage if mark.damage else details.decoration).append(what)
        self._finish(event, details)

    def _finish(self, event: CaptureEvent, details: Details) -> None:
        saved = self._store.save_details(event.event_id, details)
        if saved:
            self._on_saved(saved)
