"""Decides what a vehicle's plate says from many frames. No single frame is trusted."""

from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from app.contracts import PlateResult, PlateStatus


@dataclass(frozen=True)
class PlateRules:
    good_character: float = 0.8
    """Every character must reach this for a frame to count as a good read."""
    min_agreeing: int = 2
    """Good reads that must match the final text."""
    min_share: float = 0.6
    """Share of the votes each winning character needs."""
    looks_for_missing: int = 6
    """Clear looks without any plate before saying it is missing."""
    min_length: int = 4
    clear_enough: float = 0.35
    """Reads weaker than this share of the best one are left out: once a plate was seen from near,
    its first blurry views from far away say nothing more."""
    enough: int = 6
    """Agreeing good reads after which more frames would not change the answer."""
    pictures: int = 8
    """The best pictures of a plate that are kept, to be read together."""


def normalize(text: str) -> str:
    return "".join(c for c in text.upper() if c.isascii() and c.isalnum())


@dataclass(frozen=True)
class Read:
    text: str
    chars: tuple[float, ...]
    """Confidence of each character of text."""
    width: int
    """Plate width in pixels."""

    @property
    def weight(self) -> float:
        weakest, mean = min(self.chars), sum(self.chars) / len(self.chars)
        return (weakest * mean) * min(self.width, 160) / 40


@dataclass(frozen=True)
class PlatePicture:
    image: np.ndarray
    score: float


@dataclass
class PlateVote:
    rules: PlateRules = field(default_factory=PlateRules)
    looks: int = 0
    """Times the vehicle was close enough to show a plate."""
    found: int = 0
    reads: list[Read] = field(default_factory=list)
    pictures: tuple[PlatePicture, ...] = ()
    """The best ones, best first."""
    together: Read | None = None
    """What the pictures say when they are laid over each other."""
    confirmed: int = 0
    """Times in a row that they gave the same certain answer."""

    def with_picture(self, new: PlatePicture) -> tuple[PlatePicture, ...]:
        best = sorted((*self.pictures, new), key=lambda p: -p.score)
        return tuple(best[: self.rules.pictures])

    def saw_no_plate(self, clear: bool) -> None:
        """`clear`: the whole vehicle was near enough that a plate would have been seen."""
        self.looks += clear

    def saw_plate(self, read: Read) -> None:
        self.looks += 1
        self.found += 1
        if len(read.text) >= self.rules.min_length:
            self.reads.append(read)

    def saw_together(self, read: Read) -> None:
        if len(read.text) < self.rules.min_length:
            return
        if self._certain(read):
            same = self.together is not None and self.together.text == read.text
            self.confirmed = self.confirmed + 1 if same else 1
            self.together = read
        elif not self.confirmed:
            self.together = read

    def _certain(self, read: Read) -> bool:
        return min(read.chars) >= self.rules.good_character

    def absorb(self, other: "PlateVote") -> None:
        self.looks += other.looks
        self.found += other.found
        self.reads += other.reads
        for picture in other.pictures:
            self.pictures = self.with_picture(picture)
        if other.together and other.confirmed >= self.confirmed:
            self.together, self.confirmed = other.together, other.confirmed

    def trim(self, most: int = 60) -> None:
        """Keep the clearest reads. Only those decide, and a clip can play very often."""
        self.reads = sorted(self.reads, key=lambda r: -r.weight)[:most]

    def _winner(self) -> tuple[str, float]:
        """Vote on the length first, then on each character."""
        limit = max(r.weight for r in self.reads) * self.rules.clear_enough
        reads = [r for r in self.reads if r.weight >= limit]
        lengths: dict[int, float] = defaultdict(float)
        for read in reads:
            lengths[len(read.text)] += read.weight
        length = max(lengths, key=lambda n: lengths[n])
        same = [r for r in reads if len(r.text) == length]
        text, share = "", lengths[length] / sum(lengths.values())
        for i in range(length):
            votes: dict[str, float] = defaultdict(float)
            for read in same:
                votes[read.text[i]] += read.weight * read.chars[i]
            best = max(votes, key=lambda c: votes[c])
            text += best
            share = min(share, votes[best] / sum(votes.values()))
        return text, share

    def _agreeing(self, text: str) -> int:
        return sum(r.text == text and self._certain(r) for r in self.reads)

    def _reader_confidence(self, text: str) -> float:
        """The reader's own confidence, over the frames that gave this text."""
        same = [r for r in self.reads if r.text == text]
        if not same:
            return min(max(sum(r.chars) / len(r.chars) for r in self.reads), 0.5)
        return sum(sum(r.chars) / len(r.chars) for r in same) / len(same)

    @property
    def widest(self) -> int:
        return max((r.width for r in self.reads), default=0)

    def result(self, final: bool) -> PlateResult:
        together = self.together
        if together and self.confirmed:
            chars = together.chars
            return PlateResult(
                status=PlateStatus.READ,
                text=together.text,
                confidence=round(sum(chars) / len(chars), 3),
            )
        if self.reads:
            text, share = self._winner()
            certain = (
                self._agreeing(text) >= self.rules.min_agreeing and share >= self.rules.min_share
            )
            if together and (not certain or together.text != text):
                # Several pictures together are right more often than any one of them.
                return PlateResult(
                    status=PlateStatus.UNCLEAR,
                    text=together.text,
                    confidence=round(min(together.chars), 3),
                )
            return PlateResult(
                status=PlateStatus.READ if certain else PlateStatus.UNCLEAR,
                text=text,
                confidence=round(share * self._reader_confidence(text), 3),
            )
        if self.looks >= self.rules.looks_for_missing and not self.found:
            return PlateResult(status=PlateStatus.MISSING)
        if self.found or final:
            return PlateResult(status=PlateStatus.UNCLEAR)
        return PlateResult(status=PlateStatus.CHECKING)

    @property
    def settled(self) -> bool:
        if self.confirmed >= self.rules.min_agreeing:
            return True
        if len(self.reads) < self.rules.enough:
            return False
        text, share = self._winner()
        return share >= 0.8 and self._agreeing(text) >= self.rules.enough
