"""Lays several pictures of one plate over each other, which shows more than the best one alone.

Noise and compression marks differ from picture to picture and cancel out, but the letters stay.
"""

from collections.abc import Sequence

import cv2
import numpy as np

from app.images import Box, Image, crop

SIZE = (288, 96)
"""Width and height at which plates are laid over each other."""
ALIKE = 0.8
"""How well a picture must fit on the best one, from 0 to 1. Others would only blur it."""
FEWEST = 3


def cut_plate(vehicle: Image, box: Box) -> Image:
    """The plate with a margin, because its edges help to line pictures up."""
    return cv2.resize(crop(vehicle, box, pad=0.12), SIZE, interpolation=cv2.INTER_CUBIC)


def combine(pictures: Sequence[Image]) -> Image | None:
    """One clearer picture. The best comes first. None when too few of them fit together."""
    best = _outline(pictures[0])
    everywhere = np.full(best.shape, 255, np.uint8)
    fitting = [pictures[0].astype(np.float32)]
    for picture in pictures[1:]:
        move = np.array([[1, 0, 0], [0, 1, 0]], np.float32)
        enough = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 1e-3)
        try:
            alike, move = cv2.findTransformECC(
                best, _outline(picture), move, cv2.MOTION_AFFINE, enough, everywhere, 5
            )
        except cv2.error:  # Nothing in common
            continue
        if alike < ALIKE:
            continue
        move[:, 2] *= 2  # It was found at half the size.
        how = cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP
        moved = cv2.warpAffine(picture, move, SIZE, flags=how, borderMode=cv2.BORDER_REPLICATE)
        fitting.append(moved.astype(np.float32))
    if len(fitting) < FEWEST:
        return None
    mean = np.mean(fitting, axis=0)
    # The mean is a little soft, so bring the edges back.
    sharp = mean + 0.8 * (mean - cv2.GaussianBlur(mean, (0, 0), 2))
    return np.clip(sharp, 0, 255).astype(np.uint8)


def _outline(picture: Image) -> np.ndarray:
    """Half the size is enough to line pictures up, and four times faster."""
    small = cv2.resize(picture, (SIZE[0] // 2, SIZE[1] // 2), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)
