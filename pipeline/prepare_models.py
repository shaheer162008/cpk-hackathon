"""Downloads the pretrained models once and converts them for this computer."""

import json
import os
import shutil

import httpx

from app.config import PIPELINE
from app.models import (
    DETECTOR,
    FACE_MODEL,
    FRAME_SIZE,
    NOT_VEHICLES,
    PLATE_DETECTOR,
    PLATE_PICTURE,
    PLATE_READERS,
    TYPE_MODEL,
    TYPE_PROMPTS,
    FaceFinder,
    PlateModels,
    device,
)
from app.names import NOT_A_VEHICLE

MODELS = PIPELINE / "models"
FACE_MODEL_URL = (
    "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/" + FACE_MODEL
)


def vehicles() -> None:
    from ultralytics import YOLO  # pyright: ignore[reportPrivateImportUsage]

    kind = device()
    os.chdir(MODELS)
    # The processor version is always there too, in case the graphics card cannot be used.
    for wanted in dict.fromkeys([kind, "cpu"]):
        name = DETECTOR[wanted]
        if wanted == "cuda":
            YOLO(f"{name}.pt")
        elif not (MODELS / f"{name}_openvino_model").exists():
            YOLO(f"{name}.pt").export(format="openvino", imgsz=list(FRAME_SIZE))
    print(f"vehicle detector ready: {DETECTOR[kind]} on {kind}")


def categories() -> None:
    folder = MODELS / "vehicle-type"
    wanted = {**{t.value: p for t, p in TYPE_PROMPTS.items()}, NOT_A_VEHICLE: NOT_VEHICLES}
    stamp = folder / "prompts.json"
    if stamp.exists() and json.loads(stamp.read_text("utf-8")) == wanted:
        print("category model ready")
        return
    os.environ.setdefault("HF_HOME", str(MODELS / "huggingface"))
    import numpy as np
    import open_clip
    import openvino as ov
    import torch

    model, _, _ = open_clip.create_model_and_transforms(TYPE_MODEL[0], pretrained=TYPE_MODEL[1])
    model.eval()
    tokenizer = open_clip.get_tokenizer(TYPE_MODEL[0])
    labels, rows = [], []
    with torch.no_grad():
        for label, prompts in wanted.items():
            for prompt in prompts:
                words = [f"a photo of {prompt}", f"a traffic camera photo of {prompt} on a road"]
                vector = model.encode_text(tokenizer(words))
                vector = (vector / vector.norm(dim=-1, keepdim=True)).mean(0)
                rows.append((vector / vector.norm()).numpy())
                labels.append(label)
    folder.mkdir(parents=True, exist_ok=True)
    if not (folder / "image.xml").exists():
        example = (torch.zeros(1, 3, 224, 224),)
        converted = ov.convert_model(torch.export.export(model.visual, example))
        converted.reshape([1, 3, 224, 224])
        ov.save_model(converted, folder / "image.xml")
    np.save(folder / "text.npy", np.array(rows, np.float32))
    (folder / "labels.json").write_text(json.dumps(labels), "utf-8")
    stamp.write_text(json.dumps(wanted), "utf-8")
    del model
    # The download is five times larger than the converted model and is not needed again.
    shutil.rmtree(MODELS / "huggingface", ignore_errors=True)
    print("category model ready")


def plates() -> None:
    folder = MODELS / "plates"
    if not all((folder / f"{name}.xml").exists() for name in (PLATE_DETECTOR, *PLATE_READERS)):
        import openvino as ov
        from fast_plate_ocr.inference.hub import download_model as download_reader
        from open_image_models.detection.core.hub import download_model as download_detector

        folder.mkdir(parents=True, exist_ok=True)
        ov.save_model(
            ov.convert_model(download_detector(PLATE_DETECTOR)), folder / f"{PLATE_DETECTOR}.xml"
        )
        for name in PLATE_READERS:
            model = ov.convert_model(download_reader(name)[0])
            model.reshape([1, PLATE_PICTURE[1], PLATE_PICTURE[0], 3])
            ov.save_model(model, folder / f"{name}.xml")
    PlateModels(MODELS)
    print("plate models ready")


def faces() -> None:
    target = MODELS / FACE_MODEL
    if not target.exists():
        answer = httpx.get(FACE_MODEL_URL, follow_redirects=True, timeout=60).raise_for_status()
        target.write_bytes(answer.content)
    FaceFinder(MODELS)
    print("face blurring ready")


if __name__ == "__main__":
    MODELS.mkdir(exist_ok=True)
    vehicles()
    categories()
    plates()
    faces()
