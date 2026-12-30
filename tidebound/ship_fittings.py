from .outfit_catalogue import (SHIP_FITTING_DATA, OUTFIT_DEFINITIONS, OUTFIT_UPGRADES,
                               outfit_option, outfit_upgrade, outfit_upgrade_cost, outfit_upgrade_space)
from .ships import SHIP_CLASSES, can_carry_boat


DEFAULT_SHIP_CUSTOMISATION = dict(SHIP_FITTING_DATA["DEFAULT_SHIP_CUSTOMISATION"])
HULL_FORMS = dict(SHIP_FITTING_DATA["HULL_FORMS"])
HULL_FINISHES = {
    name: {**item, "hull": tuple(item["hull"]) if item["hull"] is not None else None,
           "trim": tuple(item["trim"]) if item["trim"] is not None else None}
    for name, item in SHIP_FITTING_DATA["HULL_FINISHES"].items()
}
SAIL_DESIGNS = {
    name: {**item, "primary": tuple(item["primary"]), "secondary": tuple(item["secondary"])}
    for name, item in SHIP_FITTING_DATA["SAIL_DESIGNS"].items()
}
SAIL_TYPES = dict(SHIP_FITTING_DATA["SAIL_TYPES"])
FLAG_DESIGNS = {
    name: {**item, "field": tuple(item["field"]), "symbol": tuple(item["symbol"])}
    for name, item in SHIP_FITTING_DATA["FLAG_DESIGNS"].items()
}
CANNON_TYPES = dict(SHIP_FITTING_DATA["CANNON_TYPES"])
CANNON_MOUNTS = dict(SHIP_FITTING_DATA["CANNON_MOUNTS"])
VISUAL_UPGRADES = dict(SHIP_FITTING_DATA["VISUAL_UPGRADES"])
SHIPS_BOATS = dict(SHIP_FITTING_DATA["SHIPS_BOATS"])
NO_BOAT = DEFAULT_SHIP_CUSTOMISATION["ships_boat"]
CUSTOMISATION_CATEGORIES = tuple(
    (key, label, globals()[catalogue_name])
    for key, label, catalogue_name in SHIP_FITTING_DATA["CUSTOMISATION_CATEGORIES"]
)


def default_ship_customisation():
    return dict(DEFAULT_SHIP_CUSTOMISATION)


def normalise_ship_customisation(value=None):
    result = default_ship_customisation()
    if isinstance(value, dict):
        for key, _, options in CUSTOMISATION_CATEGORIES:
            selected = value.get(key)
            if key == "cannon_mount" and selected == "Rotating Turrets":
                selected = "Broadside Batteries"
            if selected in options:
                result[key] = selected
    return result


def ship_customisation_option(customisation, category):
    key = category
    selected = normalise_ship_customisation(customisation).get(key)
    catalogues = {name: options for name, _, options in CUSTOMISATION_CATEGORIES}
    return catalogues[key][selected]


def ship_customisation_price(category, option):
    catalogues = {name: options for name, _, options in CUSTOMISATION_CATEGORIES}
    return int(catalogues[category][option]["price"])



def ship_fitting_available(ship_type, category, option):
    stats = SHIP_CLASSES.get(ship_type)
    catalogues = {key: options for key, _, options in CUSTOMISATION_CATEGORIES}
    if stats is None or category not in catalogues or option not in catalogues[category]:
        return False
    if category == "ships_boat":
        return option == NO_BOAT or can_carry_boat(ship_type, option)
    if category == "cannon_mount":
        mode = CANNON_MOUNTS[option]["mode"]
        cannon_limit = int(stats["max_cannons"])
        minimum_cannons = int(CANNON_MOUNTS[option].get("minimum_ship_cannons", 0))
        if mode == "chasers" and cannon_limit < minimum_cannons:
            return False
    return True

def ship_customisation_effects(customisation):
    selection = normalise_ship_customisation(customisation)
    hull = HULL_FORMS[selection["hull_form"]]
    sails = SAIL_TYPES[selection["sail_type"]]
    visual = VISUAL_UPGRADES[selection["visual_upgrade"]]
    return {
        "hull": hull["hull"] * (1.035 if visual["style"] == "bulwarks" else 1.0),
        "speed": hull["speed"] * sails["speed"] * (0.985 if visual["style"] in {"gilded", "gallery"} else 1.0),
        "turn": hull["turn"] * sails["turn"],
        "cargo": hull["cargo"],
        "length": hull["length"],
        "beam": hull["beam"],
        "profile": hull["profile"],
        "sail_force": sails["force"],
    }
