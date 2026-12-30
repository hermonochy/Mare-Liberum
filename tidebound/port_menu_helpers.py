"""Quick comparisons shown beside a picture, so that a captain can shop without reading."""
from .ships import SHIP_CLASSES

SHIP_STATISTICS = (("Hull", "hull"), ("Speed", "speed"), ("Turning", "turn"), ("Guns", "guns"), ("Cargo", "cargo"))
FITTING_MEASURES = {
    "hull_form": (("Strength", lambda fitting: fitting["hull"]), ("Speed", lambda fitting: fitting["speed"]),
                  ("Turning", lambda fitting: fitting["turn"]), ("Cargo", lambda fitting: fitting["cargo"])),
    "sail_type": (("Speed", lambda fitting: fitting["speed"]), ("Drive", lambda fitting: fitting["force"]), ("Turning", lambda fitting: fitting["turn"])),
    "cannon_type": (("Damage", lambda gun: gun["damage"]), ("Range", lambda gun: gun["speed"] * gun["life"]), ("Rate of fire", lambda gun: 1.0 / gun["reload"])),
}
REFIT_EFFECTS = {
    "hull": "+25 hull", "cargo": "+12 cargo", "rudder": "Turns faster", "rigging": "Sails faster", "cannons": "+1 gun a side",
}


def ship_statistics(ship_type, compared_with):
    """(name, her share of the best any ship has, the other ship's share) for each statistic."""
    rows = []
    for name, key in SHIP_STATISTICS:
        best = max(float(stats[key]) for stats in SHIP_CLASSES.values())
        rows.append((name, *((float(SHIP_CLASSES[ship][key]) / best) ** 0.6 for ship in (ship_type, compared_with))))
    return rows


def boat_qualities(boat):
    stats = SHIP_CLASSES[boat]
    return [
        f"Room for {stats['max_crew']}", f"Speed {stats['speed']:.0f}",
        "Sails and oars" if stats["masts"] else "Oars only", f"Hold {stats['cargo']:.0f}",
    ]


def fitting_effects(category, fitting, fitted_now):
    """(words, whether it is an improvement) for each way a fitting differs from the one it would replace."""
    effects = []
    for name, measure in FITTING_MEASURES.get(category, ()):
        change = round((measure(fitting) / measure(fitted_now) - 1.0) * 100)
        if change:
            effects.append((f"{name} {change:+d}%", change > 0))
    return effects
