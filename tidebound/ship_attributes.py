"""What each ship is like. Missions, events and the world's own traffic all use these words."""

from . import world_data

SHIP_ATTRIBUTES = {
    "aggressive": "Goes looking for enemies",
    "fighting": "Fights whatever comes near",
    "fleeing": "Runs from danger",
    "hunting": "Is after you in particular",
    "guarding": "Keeps watch over these waters",
    "escort": "Protects the ship she sails with",
    "stubborn": "Never breaks off a fight",
    "yielding": "Will strike her colours if boarded",
    "veteran": "A practised crew",
    "laden": "Her hold is full",
    "bounty": "There is a price on her",
    "urgent": "Pressing on with all the sail she'll carry",
    "leisurely": "In no hurry to be anywhere",
}
CONDUCT = ("aggressive", "fighting", "fleeing")
CONTRADICTIONS = (
    ("aggressive", "fleeing"), ("stubborn", "fleeing"), ("stubborn", "yielding"),
    ("hunting", "fleeing"), ("hunting", "guarding"), ("hunting", "escort"), ("guarding", "escort"),
    ("urgent", "leisurely"),
)
DEFAULT_CONDUCT = "fighting"


def parse_attributes(words, default_conduct=()):
    """Check a list of attributes. If none of them says how she behaves in a fight, add the defaults."""
    chosen = {str(word).strip().lower() for word in words if str(word).strip()}
    unknown = sorted(chosen.difference(SHIP_ATTRIBUTES))
    if unknown:
        raise ValueError(f"unknown ship attribute {', '.join(unknown)} (known: {', '.join(SHIP_ATTRIBUTES)})")
    if not chosen.intersection(CONDUCT):
        chosen.update(default_conduct)
    for first, second in CONTRADICTIONS:
        if first in chosen and second in chosen:
            raise ValueError(f"a ship cannot be both {first} and {second}")
    return [name for name in SHIP_ATTRIBUTES if name in chosen]


def attributes_for_role(rng, role):
    """Pick the attributes of a ship nobody has written any for, from the world's SHIP_ATTRIBUTES table."""
    choices = world_data.SHIP_ATTRIBUTES.get(role)
    if not choices:
        return [DEFAULT_CONDUCT]
    weights = [float(weight) for weight, _ in choices]
    return parse_attributes(rng.choices([words for _, words in choices], weights=weights)[0], (DEFAULT_CONDUCT,))


def describe_attributes(attributes):
    return ", ".join(attributes).capitalize()
