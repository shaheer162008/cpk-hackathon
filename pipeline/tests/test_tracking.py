from app.tracking import Detection, Tracker, find_riders

RED, BLUE = (100.0, 350.0, 200.0), (100.0, 0.0, -150.0)


def bike(x: int, *, width: int = 80, colour: tuple[float, float, float] = RED) -> Detection:
    return Detection("bike", 0.8, (x, 200, x + width, 330), colour)


def person(x: int, *, feet: int = 300, colour: tuple[float, float, float] = RED) -> Detection:
    return Detection("person", 0.8, (x, 120, x + 90, feet), colour)


def test_a_motorcycle_seen_in_two_halves_is_one() -> None:
    halves = [bike(100, width=45), bike(140, width=45)]
    found = find_riders([*halves, person(100)])
    assert [d.kind for d in found] == ["bike", "bike"]
    assert len(Tracker().update(found, 0.0)) == 1
    assert len(Tracker().update(find_riders(halves), 0.0)) == 2


def test_two_riders_side_by_side_stay_two() -> None:
    found = find_riders([bike(100), bike(210), person(95), person(205)])
    assert len(Tracker().update(found, 0.0)) == 2


def test_somebody_on_foot_is_not_a_vehicle() -> None:
    assert Tracker().update(find_riders([person(100)]), 0.0) == []


def test_a_hidden_motorcycle_is_followed_by_its_rider() -> None:
    tracker, track = Tracker(), 0
    for i in range(5):
        [(track, _)] = tracker.update(
            find_riders([bike(100 + 10 * i), person(95 + 10 * i)]), i / 10
        )
    # Something in front hides the motorcycle and the rider's legs.
    [(same, seen)] = tracker.update(find_riders([person(145, feet=210)]), 0.5)
    assert same == track and seen.hidden
    assert abs(seen.box[3] - 330) < 25  # Its wheels are where they would be.


def test_another_rider_does_not_take_over() -> None:
    tracker = Tracker()
    for i in range(5):
        tracker.update(find_riders([bike(100), person(95)]), i / 10)
    assert tracker.update(find_riders([person(95, colour=BLUE)]), 0.5) == []
