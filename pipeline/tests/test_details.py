import json

import numpy as np

from app.details import Gemini, Mark, _parse, around


def answer(**said: object) -> dict[str, object]:
    base = {"make": "Suzuki", "model": "Mehran", "colour": "white", "certainty": "high"}
    text = json.dumps({**base, "damage": [], "decoration": [], **said})
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


def test_an_unclear_picture_gives_no_name() -> None:
    assert _parse(answer()).details.model == "Mehran"
    small = _parse(answer(), small=True).details
    assert (small.make, small.model, small.colour) == (None, None, "white")
    medium = _parse(answer(certainty="medium")).details
    assert (medium.make, medium.model) == ("Suzuki", None)
    assert _parse(answer(certainty="low")).details.make is None


def test_only_what_is_seen_clearly_is_listed() -> None:
    marks = [
        {"what": "Sticker on the roof", "box_2d": [100, 100, 200, 400], "clear": True},
        {"what": "Dent", "box_2d": [0, 0, 100, 100], "clear": False},
    ]
    said = _parse(answer(decoration=marks, damage=marks[1:]))
    assert said.marks == [Mark("Sticker on the roof", [100, 100, 200, 400], damage=False)]


class Reads(Gemini):
    """Sees a sticker each time and reads the given words. It never sees the dent."""

    def __init__(self, *words: str) -> None:
        super().__init__([], "none")
        self.words = list(words)

    def _ask(self, body: dict[str, object]) -> dict[str, object]:
        words = self.words.pop(0) if "Sticker" in str(body) else None
        sticker = {"seen": True, "words": words, "box_2d": [500, 200, 700, 800]}
        dent = {"seen": False, "words": None, "box_2d": [0, 0, 500, 500]}
        pictures = str(body).count("inline_data")
        text = json.dumps([sticker, dent][:pictures] if "Sticker" in str(body) else [dent])
        return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


def test_only_what_a_second_look_confirms_is_kept() -> None:
    image = np.zeros((400, 600, 3), np.uint8)
    sticker = Mark("Sticker", [100, 100, 200, 400], damage=False)
    dent = Mark("Dent", [500, 500, 700, 700], damage=True)
    whole = Mark("Flag", [0, 0, 1000, 1000], damage=False)

    def texts(*words: str) -> list[str]:
        return [what for _, what, _ in Reads(*words).confirm(image, [sticker, dent, whole])]

    assert texts("Masha Allah", "MASHA ALLAH", "Masha Allah", "", "") == ['Sticker: "Masha Allah"']
    assert texts("ADMI", "MADNI", "MADNI", "MADNI", "") == ['Sticker: "MADNI"']
    assert texts("ADMI Group", "MADNI Group", "Group", "Group", "") == ['Sticker: "Group"']
    assert texts("ABC", "XYZ", "", "VW", "") == ["Sticker, words not confirmed"]


def test_an_area_that_cannot_be_right_is_left_out() -> None:
    image = np.zeros((400, 600, 3), np.uint8)
    assert around(image, [100, 100, 200, 400]) == (23, 26, 276, 94)
    assert around(image, [0, 0, 1000, 1000]) is None
    assert around(image, [200, 400, 100, 100]) is None
    assert around(image, []) is None
