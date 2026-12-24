"""Plays the test clip at normal speed and compares the result with the hand-checked list.

Run `npm run measure` in the top folder while the app is stopped. The clip has to keep up like a
live camera, so a slow computer, or one on battery, gives a lower score.
"""

import argparse
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.config import PIPELINE, Settings
from app.contracts import PlateStatus
from app.default_camera import DEFAULT_ROAD_VEHICLES, DEFAULT_SIDES
from app.engine import Engine, Models
from app.events import Vehicle
from app.names import NAMES
from app.plates import normalize
from app.road import RoadFinder
from app.scoring import Known, Score, compare, load
from app.source import Source


def play(models: Models, video: Path, passes: int) -> tuple[list[Vehicle], list[float]]:
    delays: list[float] = []
    with ThreadPoolExecutor(2) as background:
        engine = Engine(
            models,
            DEFAULT_SIDES,
            road=RoadFinder(DEFAULT_ROAD_VEHICLES),
            looped=True,
            background=background.submit,
        )
        source = Source(str(video), video=True)
        source.start()
        try:
            number = current = 0
            while True:
                frame = source.next(number)
                if frame is None:
                    continue
                if frame.play != current:
                    engine.events.next_loop()
                    current = frame.play
                    if current >= passes:
                        return engine.events.earlier, delays
                number = frame.number
                engine.frame(frame.image, frame.at, frame.t)
                delays.append(time.monotonic() - frame.clock)
        finally:
            source.stop()


def report_side(side: str, pairs: list[tuple[Known, list[Vehicle]]]) -> None:
    print(f"\n{side.capitalize()} side: {sum(1 for _, events in pairs if events)} of {len(pairs)}")
    real = Counter(known.type for known, _ in pairs)
    right: Counter[str] = Counter()
    for known, events in pairs:
        category = events[0].category() if events else None
        right[known.type] += category is not None and category[0].value == known.type
    for kind, count in real.most_common():
        print(f"  {NAMES[kind]:<22}{right[kind]} of {count} found with the right type")
    print("  Plates a person can read:")
    for known, events in pairs:
        if known.plate_view != "clear":
            continue
        plate = events[0].plate.result(final=True) if events else None
        said = f"{plate.text or ''} {plate.status.value}" if plate else "vehicle not found"
        print(f"    {known.plate:<10}{said}")


def report(score: Score, delays: list[float], passes: int) -> None:
    found = [(known, events) for known, events in score.pairs if events]
    counted = sum(len(events) for _, events in found) + len(score.extra)
    print(f"\nReal vehicles: {len(score.pairs)}. Found: {len(found)}. Counted: {counted}.")
    print(f"Frames looked at each pass: {len(delays) // passes}")
    print(f"Delay: {1000 * sum(delays) / len(delays):.0f} ms, longest {1000 * max(delays):.0f} ms")

    for side in dict.fromkeys(known.side for known, _ in score.pairs):
        report_side(side, [pair for pair in score.pairs if pair[0].side == side])

    wrong = [
        events[0].plate.result(final=True).text
        for known, events in found
        if (plate := events[0].plate.result(final=True)).status is PlateStatus.READ
        and normalize(plate.text or "") != known.plate
    ]
    print(f"\nPlates called read that are wrong: {', '.join(map(str, wrong)) or 'none'}")

    print("\nWhat is wrong:")
    for known, events in score.pairs:
        if not events:
            print(f"  missed: {known.what} ({known.side} side), at {known.path[0][0]:.1f} s")
        elif len(events) > 1:
            print(f"  counted {len(events)} times: {known.what}")
    for vehicle in score.extra:
        print(f"  not a vehicle on the list: at {vehicle.path.t[0]:.1f} s")
    for _, names in score.mixed:
        print(f"  two vehicles in one record: {names}")


def main() -> None:
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--passes", type=int, default=1, help="times to play the clip")
    passes = options.parse_args().passes
    settings = Settings()  # pyright: ignore[reportCallIssue]
    video = settings.default_video
    models = Models.load(settings.models_dir)
    vehicles, delays = play(models, video, passes)
    known = load(PIPELINE / "evaluation" / f"{video.stem}.json")
    report(compare(known, vehicles), delays, passes)


if __name__ == "__main__":
    main()
