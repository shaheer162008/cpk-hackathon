"""The road is found from where vehicles drive."""

from app.contracts import Side
from app.events import inside
from app.road import RoadFinder

W, H = 1920, 1080


def drive(finder: RoadFinder, track: int, start: tuple[int, int], end: tuple[int, int]) -> None:
    for i in range(20):
        x = start[0] + (end[0] - start[0]) * i // 19
        y = start[1] + (end[1] - start[1]) * i // 19
        size = 60 + (y - 400) // 4
        finder.see([(track, (x - size, y - size, x + size, y), False)], W, H)


def two_way_road() -> RoadFinder:
    finder = RoadFinder()
    for i in range(10):
        drive(finder, i, (1300 + 20 * i, 450), (900 + 60 * i, 1000))
        drive(finder, 100 + i, (300 + 20 * i, 1000), (900 + 10 * i, 450))
    finder.restart()
    return finder


def test_both_directions_become_a_side() -> None:
    found = two_way_road().find([])
    assert found is not None
    sides, seen = found
    assert seen == 20
    assert {s.direction for s in sides} == {"towards", "away"}
    right = next(s for s in sides if s.direction == "towards")
    assert inside(right.zone, 1200 / W, 800 / H)
    assert not inside(right.zone, 400 / W, 900 / H)


def test_too_few_vehicles_give_no_answer() -> None:
    finder = RoadFinder()
    for i in range(5):
        drive(finder, i, (1300, 450), (900, 1000))
    finder.restart()
    assert finder.find([]) is None


def test_the_operators_choices_stay() -> None:
    old = Side(side_id="far", name="Service lane", zone=[(0, 0), (1, 0), (1, 1)])
    found = two_way_road().find([old])
    assert found is not None
    far = next(s for s in found[0] if s.side_id == "far")
    assert far.name == "Service lane"


def test_one_busy_side_keeps_its_name() -> None:
    near = Side(side_id="near", name="Near side", zone=[(0.3, 0.35), (1, 0.35), (1, 1), (0.3, 1)])
    far = Side(side_id="far", name="Far side", zone=[(0, 0.35), (0.3, 0.35), (0, 1)])
    finder = RoadFinder()
    for i in range(14):
        drive(finder, i, (1300 + 20 * i, 450), (900 + 60 * i, 1000))
    finder.restart()
    found = finder.find([near, far])
    assert found is not None
    assert [s.name for s in found[0]] == ["Near side"]


def test_the_same_clip_again_teaches_nothing_new() -> None:
    finder = two_way_road()
    before = finder.find([])
    assert before is not None
    drive(finder, 1, (100, 450), (100, 1000))
    finder.restart()
    assert finder.find(before[0]) is None


def test_traffic_across_the_picture_is_judged_by_that() -> None:
    finder = RoadFinder()
    for i in range(14):
        drive(finder, i, (200, 700 + 5 * i), (1500, 480 + 5 * i))
    finder.restart()
    found = finder.find([])
    assert found is not None
    assert [s.direction for s in found[0]] == ["left_to_right"]


def test_both_sides_are_found_from_a_bridge() -> None:
    finder = RoadFinder()
    for i in range(10):
        drive(finder, i, (1000, 440), (1300 + 60 * i, 1000))
        drive(finder, 100 + i, (100 + 40 * i, 1000), (850, 440))
    finder.restart()
    found = finder.find([])
    assert found is not None
    assert {s.direction for s in found[0]} == {"towards", "away"}
