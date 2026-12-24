import threading
from pathlib import Path

import av
import numpy as np
import pytest

from app.source import Source, middle_picture, read_all, reversed_copy


def video(path: Path, kind: str) -> Path:
    """Ten frames of 160 grey, with a red block."""
    image = np.full((120, 160, 3), 160, np.uint8)
    image[40:80, 40:80] = (0, 0, 200)
    with av.open(str(path), "w") as out:
        stream = out.add_stream("mpeg4" if kind == "yuv420p" else "mjpeg", rate=25)
        coder = stream.codec_context
        coder.width, coder.height, coder.pix_fmt = 160, 120, kind
        for _ in range(10):
            out.mux(stream.encode(av.VideoFrame.from_ndarray(image, format="bgr24")))
        out.mux(stream.encode())
    return path


@pytest.mark.parametrize("kind", ["yuv420p", "yuvj420p"])
def test_colours_stay_true(tmp_path: Path, kind: str) -> None:
    frames = list(read_all(video(tmp_path / "a.mkv", kind)))
    assert len(frames) == 10
    blue, green, red = frames[5][60, 60].astype(int)
    assert red > 180 and blue < 30 and green < 30
    assert abs(int(frames[5][10, 10].mean()) - 160) < 6


def test_a_video_plays_again_from_the_start(tmp_path: Path) -> None:
    source = Source(str(video(tmp_path / "a.mkv", "yuv420p")), video=True)
    source.start()
    try:
        number, plays = 0, set()
        while len(plays) < 3:
            frame = source.next(number)
            assert frame is not None
            number = frame.number
            plays.add(frame.play)
    finally:
        source.stop()
    assert plays == {0, 1, 2}


def test_a_video_can_play_only_once(tmp_path: Path) -> None:
    source = Source(str(video(tmp_path / "a.mkv", "yuv420p")), video=True, once=True)
    source.start()
    try:
        number, plays = 0, set()
        while frame := source.next(number, timeout=3):
            number = frame.number
            plays.add(frame.play)
    finally:
        source.stop()
    assert source.ended and not source.failed
    assert plays == {0}


def test_a_broken_file_is_reported(tmp_path: Path) -> None:
    broken = tmp_path / "a.mp4"
    broken.write_bytes(b"not a video")
    source = Source(str(broken), video=True)
    source.start()
    assert source.next(0, timeout=3) is None
    source.stop()
    assert source.failed
    assert middle_picture(str(broken), video=True) is None


def test_a_video_is_played_backwards(tmp_path: Path) -> None:
    clip = tmp_path / "a.mp4"
    with av.open(str(clip), "w") as out:
        stream = out.add_stream("mpeg4", rate=25)
        stream.width, stream.height, stream.pix_fmt = 160, 120, "yuv420p"
        for grey in range(40, 200, 10):
            image = np.full((120, 160, 3), grey, np.uint8)
            out.mux(stream.encode(av.VideoFrame.from_ndarray(image, format="bgr24")))
        out.mux(stream.encode())
    stop = threading.Event()
    copy = reversed_copy(clip, tmp_path / "videos", stop)
    assert copy is not None
    greys = [image.mean() for image in read_all(copy)]
    assert np.abs(np.array(greys) - np.arange(190, 30, -10)).max() < 4


def test_preparing_the_backwards_video_can_be_stopped(tmp_path: Path) -> None:
    stop = threading.Event()
    stop.set()
    clip = video(tmp_path / "a.mkv", "yuv420p")
    assert reversed_copy(clip, tmp_path / "videos", stop) is None
    assert not list((tmp_path / "videos").iterdir())
