import cv2
import numpy as np

from app.combine import SIZE, combine
from app.contracts import PlateStatus
from app.plates import PlatePicture, PlateVote, Read


def read(text: str, sure: float = 0.95, width: int = 80) -> Read:
    return Read(text, (sure,) * len(text), width)


def test_one_wrong_frame_does_not_change_the_plate() -> None:
    vote = PlateVote()
    for text in ("CBB313", "CBB313", "C8B313", "CBB313"):
        vote.saw_plate(read(text))
    result = vote.result(final=True)
    assert result.status is PlateStatus.READ
    assert result.text == "CBB313"


def test_weak_reads_stay_unclear() -> None:
    vote = PlateVote()
    for text in ("WCM3795", "KCN4795", "WCN4796"):
        vote.saw_plate(read(text, sure=0.4))
    assert vote.result(final=True).status is PlateStatus.UNCLEAR


def test_a_plate_never_found_is_missing_only_after_enough_looks() -> None:
    vote = PlateVote()
    vote.saw_no_plate(clear=True)
    assert vote.result(final=False).status is PlateStatus.CHECKING
    assert vote.result(final=True).status is PlateStatus.UNCLEAR
    for _ in range(6):
        vote.saw_no_plate(clear=True)
    assert vote.result(final=True).status is PlateStatus.MISSING


def test_pictures_read_together_decide() -> None:
    vote = PlateVote()
    for text in ("8VP596", "8VP596", "BVP596"):
        vote.saw_plate(read(text))
    vote.saw_together(read("BVP596", sure=0.6))
    uncertain = vote.result(final=True)
    assert (uncertain.status, uncertain.text) == (PlateStatus.UNCLEAR, "BVP596")
    vote.saw_together(read("BVP596"))
    assert vote.result(final=True).status is PlateStatus.READ
    assert not vote.settled
    vote.saw_together(read("BVP596"))
    assert vote.settled


def test_an_uncertain_combination_does_not_hide_a_certain_plate() -> None:
    vote = PlateVote()
    for _ in range(3):
        vote.saw_plate(read("CBB313"))
    vote.saw_together(read("CBB313", sure=0.7))
    assert vote.result(final=True).status is PlateStatus.READ


def test_only_the_best_pictures_are_kept() -> None:
    vote = PlateVote()
    for score in range(20):
        vote.pictures = vote.with_picture(PlatePicture(np.zeros((1, 1)), score))
    assert [p.score for p in vote.pictures] == [19, 18, 17, 16, 15, 14, 13, 12]


def test_moved_and_noisy_pictures_become_one_clear_one() -> None:
    clean = np.full((SIZE[1], SIZE[0], 3), 200, np.uint8)
    cv2.putText(clean, "ABC 123", (30, 62), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (20, 20, 20), 5)
    noise = np.random.default_rng(1)
    pictures = []
    for shift in (0, 3, -4, 6, -2, 5):
        move = np.array([[1, 0, shift], [0, 1, shift / 3]], np.float32)
        moved = cv2.warpAffine(clean, move, SIZE, borderMode=cv2.BORDER_REPLICATE)
        pictures.append((moved + noise.normal(0, 25, moved.shape)).clip(0, 255).astype(np.uint8))
    together = combine(pictures)
    assert together is not None

    def error(picture: np.ndarray) -> float:
        return float(np.abs(picture.astype(float) - clean).mean())

    assert error(together) < 0.85 * error(pictures[0])
    assert combine(pictures[:2]) is None
