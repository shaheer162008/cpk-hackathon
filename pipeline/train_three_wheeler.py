"""Teaches the category model what a rickshaw looks like. Only needed to improve it again.

The category model describes a picture with 512 numbers. This finds the weights that tell a rickshaw
from other vehicles by those numbers, and saves them in app/three_wheeler.npy. It needs no graphics
card, and takes about 40 minutes, mostly for the downloads.

The pictures, kept in training-images, outside git. None is from our own clips.
- Rickshaws, cars and trucks: "Tuk Tuk and Rickshaw Detection Dataset" by shravya11, the parts that
  are CC BY 4.0. https://huggingface.co/datasets/shravya11/tuk-tuk-detection
- Vans, trucks, buses and cars: Open Images V7 by Google. The boxes are CC BY 4.0 and the pictures
  are listed as CC BY 2.0. https://storage.googleapis.com/openimages/web/index.html

    uv run python train_three_wheeler.py
"""

import csv
import json
import random
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import httpx
import numpy as np

from app.config import Settings
from app.images import Image
from app.models import THREE_WHEELER_WEIGHTS, TypeClassifier

FROM = "https://huggingface.co/datasets/shravya11/tuk-tuk-detection/resolve/main"
PARTS = ["train", "valid", "test", "rickshaw/train", "rickshaw/valid", "rickshaw/test"]
PICTURES = Path(__file__).parent.parent / "training-images" / "three-wheeler"

OPEN_IMAGES_BOXES = "https://storage.googleapis.com/openimages/v5"
OPEN_IMAGES = "https://s3.amazonaws.com/open-images-dataset"
OTHERS = PICTURES.with_name("other-vehicles")
OPEN_KINDS = {
    "/m/0h2r6": "van",
    "/m/012n7d": "van",  # Ambulance
    "/m/07r04": "heavy",  # Truck
    "/m/01bjv": "heavy",  # Bus
    "/m/0k4j": "car",
}
MOST_OF_ONE_KIND = 700

Labelled = list[tuple[Path, list[tuple[str, list[float]]]]]
"""Pictures, with the kind and box of every vehicle in them: left, top, width and height."""
RICKSHAW = {"tuktuk", "Rickshaw", "rickshaw", "auto", "auto-rickshaw"}
KINDS = {**dict.fromkeys(RICKSHAW, "rickshaw"), "car": "car"}
KINDS |= dict.fromkeys(["bus", "truck", "lorry"], "heavy")
SMALLEST = 50
MOST_OF_ONE_VIDEO = 45
KEEP_SIMPLE = 1e-4
"""Higher makes the weights smaller: fewer mistakes with cars, but fewer rickshaws found."""
HEAVY_COUNTS = 3
STRICTER = 0.45
"""Buses and trucks look most like rickshaws to the model. On pictures it had not learned from,
these two take trucks called rickshaws from 16% to 5%, and rickshaws found from 99% to 93%."""


def origin(name: str) -> str:
    """The video or photo a picture was made from. Its copies must not be in both groups."""
    name = name.split(".rf.")[0]
    video = re.match(r"(Video\d+)_", name)
    return video.group(1) if video else re.sub(r"_(jpg|png|jpeg)$", "", name)


def download(address: str, target: Path) -> bool:
    if target.exists():
        return True
    try:
        answer = httpx.get(address, follow_redirects=True, timeout=60).raise_for_status()
    except httpx.HTTPError:
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(answer.content)
    return True


def rickshaws(part: str) -> Labelled:
    labels = PICTURES / part / "_annotations.coco.json"
    if not download(f"{FROM}/{part}/{labels.name}", labels):
        raise SystemExit(f"The list of pictures could not be downloaded: {part}")
    given = json.loads(labels.read_text("utf-8"))
    names = {c["id"]: c["name"] for c in given["categories"]}
    boxes: dict[int, list[tuple[str, list[float]]]] = defaultdict(list)
    for box in given["annotations"]:
        kind = KINDS.get(names[box["category_id"]])
        if kind and min(box["bbox"][2:]) >= SMALLEST:
            boxes[box["image_id"]].append((kind, box["bbox"]))
    pictures = [p for p in given["images"] if p["id"] in boxes]
    random.Random(3).shuffle(pictures)
    taken: Counter[str] = Counter()
    chosen = []
    for picture in pictures:
        source = origin(picture["file_name"])
        if taken[source] < (MOST_OF_ONE_VIDEO if source.startswith("Video") else 1):
            taken[source] += 1
            chosen.append((PICTURES / part / picture["file_name"], boxes[picture["id"]]))
    return fetch(f"{FROM}/{part}", chosen)


def others(part: str) -> Labelled:
    """Large, whole vehicles of Open Images. Their boxes are shares of the picture."""
    boxes = OTHERS / f"{part}.csv"
    if not download(f"{OPEN_IMAGES_BOXES}/{part}-annotations-bbox.csv", boxes):
        raise SystemExit(f"The list of pictures could not be downloaded: {part}")
    found: dict[str, list[tuple[str, list[float]]]] = defaultdict(list)
    taken: Counter[str] = Counter()
    unsuitable = ("IsGroupOf", "IsDepiction", "IsInside", "IsTruncated")
    with boxes.open(encoding="utf-8") as file:
        for row in csv.DictReader(file):
            kind = OPEN_KINDS.get(row["LabelName"])
            if kind is None or any(row[name] != "0" for name in unsuitable):
                continue
            left, right, top, bottom = (float(row[k]) for k in ("XMin", "XMax", "YMin", "YMax"))
            if right - left > 0.12 and bottom - top > 0.12 and taken[kind] < MOST_OF_ONE_KIND:
                taken[kind] += 1
                found[row["ImageID"]].append((kind, [left, top, right - left, bottom - top]))
    chosen = [(OTHERS / part / f"{name}.jpg", given) for name, given in found.items()]
    return fetch(f"{OPEN_IMAGES}/{part}", chosen)


def fetch(address: str, chosen: Labelled) -> Labelled:
    with ThreadPoolExecutor(8) as pool:
        there = pool.map(lambda c: download(f"{address}/{c[0].name}", c[0]), chosen)
        return [c for c, ok in zip(chosen, there, strict=True) if ok]


def cut(image: Image, box: list[float]) -> Image:
    if max(box) <= 1:
        box = [v * size for v, size in zip(box, (image.shape[1], image.shape[0]) * 2, strict=True)]
    x, y, width, height = (int(max(0, v)) for v in box)
    return image[y : y + height, x : x + width]


def fit(x: np.ndarray, is_rickshaw: np.ndarray, importance: np.ndarray) -> np.ndarray:
    """Logistic regression with Newton's method. The last weight is the constant."""
    x = np.c_[x, np.ones(len(x))]
    importance = importance / importance.sum()
    simple = np.array([KEEP_SIMPLE] * (x.shape[1] - 1) + [1e-9])
    weights = np.zeros(x.shape[1])
    for _ in range(60):
        share = 1 / (1 + np.exp(-x @ weights))
        curve = np.maximum(share * (1 - share), 1e-6) * importance
        slope = x.T @ ((share - is_rickshaw) * importance) + simple * weights
        step = np.linalg.solve((x * curve[:, None]).T @ x + np.diag(simple), slope)
        weights -= step
        if np.abs(step).max() < 1e-6:
            break
    return weights


def balance(kinds: np.ndarray, sources: np.ndarray) -> np.ndarray:
    """Rickshaws count as much as all others, and long videos do not drown single photos."""
    same = Counter(zip(kinds, sources, strict=True))
    out = np.array([same[pair] ** -0.5 for pair in zip(kinds, sources, strict=True)])
    others = len(set(kinds)) - 1
    for kind in set(kinds):
        out[kinds == kind] /= out[kinds == kind].sum() * (1 if kind == "rickshaw" else others)
    out[kinds == "heavy"] *= HEAVY_COUNTS
    return out


def main() -> None:
    model = TypeClassifier(Settings().models_dir)  # pyright: ignore[reportCallIssue]
    numbers, kinds, sources = [], [], []
    pictures = [found for part in PARTS for found in rickshaws(part)]
    pictures += [found for part in ("validation", "test") for found in others(part)]
    print(f"{len(pictures)} pictures", flush=True)
    for path, found in pictures:
        image = cv2.imread(str(path))
        if image is None:
            continue
        for kind, box in found:
            crop = cut(image, box)
            if crop.size:
                numbers.append(model.describe(crop))
                kinds.append(kind)
                sources.append(origin(path.name))
    print(f"{len(kinds)} vehicles", flush=True)
    x, kind, source = np.array(numbers, float), np.array(kinds), np.array(sources)
    is_rickshaw, importance = (kind == "rickshaw").astype(float), balance(kind, source)

    # Measured only on pictures that were not used to learn.
    share = np.zeros(len(x))
    names = np.random.default_rng(0).permutation(sorted(set(sources)))
    for group in np.array_split(names, 8):
        held = np.isin(source, group)
        weights = fit(x[~held], is_rickshaw[~held], importance[~held])
        share[held] = 1 / (1 + np.exp(STRICTER - x[held] @ weights[:-1] - weights[-1]))
    for name in sorted(set(kinds)):
        print(f"{name}: {(share[kind == name] > 0.5).mean():.1%} called a rickshaw")

    weights = fit(x, is_rickshaw, importance)
    weights[-1] -= STRICTER
    np.save(THREE_WHEELER_WEIGHTS, weights.astype(np.float32))
    print(f"saved {THREE_WHEELER_WEIGHTS.name}")


if __name__ == "__main__":
    main()
