"""Colour names that people use for the same thing, so that a maroon car is found as red."""

FAMILIES = [
    ("red", "maroon", "burgundy", "crimson", "wine"),
    ("white", "cream", "pearl"),
    ("grey", "gray", "silver", "charcoal"),
    ("blue", "navy", "teal", "turquoise"),
    ("green", "olive"),
    ("yellow", "gold", "mustard"),
    ("brown", "beige", "tan", "bronze"),
]


def alike(colour: str) -> list[str]:
    """The word itself and the other names of its colour: "dark red" gives red, maroon, ..."""
    words = colour.lower().split()
    out = [name for family in FAMILIES if any(w in family for w in words) for name in family]
    return out or [colour.lower()]


def same_colour(wanted: str, seen: str) -> bool:
    return any(name in seen.lower() for name in alike(wanted))
