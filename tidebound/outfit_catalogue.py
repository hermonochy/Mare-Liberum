import json
import math
from pathlib import Path

from .ships import SHIP_CLASSES, is_ships_boat

OUTFIT_DATA_DIRECTORY = Path(__file__).resolve().parent.parent / "outfits"


def ships_boat_outfits():
    """Every ship class small enough to be carried is also a fitting that a bigger one can buy."""
    return {
        f"boat_{name.lower().replace(' ', '_')}": {
            "id": f"boat_{name.lower().replace(' ', '_')}", "name": name, "category": "ships_boat", "group": "Ship's Boats",
            "space": float(stats["stowed_space"]), "costs": 0.0, "price": int(stats["cost"]), "detail": stats["description"],
            "properties": {"price": int(stats["cost"]), "detail": stats["description"]}, "install_limit": 1, "resale_fraction": 0.5,
        }
        for name, stats in SHIP_CLASSES.items() if is_ships_boat(name)
    }


def load_outfit_catalogue(directory=OUTFIT_DATA_DIRECTORY):
    directory = Path(directory)
    try:
        catalogue = json.loads((directory / "catalogue.mare").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Unable to load outfit catalogue from {directory}: {error}") from error
    if catalogue.get("format") != "MARE_OUTFIT_CATALOGUE" or catalogue.get("version") != 1:
        raise ValueError(f"Unsupported outfit catalogue format in {directory}.")
    listed_outfits = list(catalogue.get("outfits", []))
    if len(listed_outfits) != len(set(listed_outfits)):
        raise ValueError("The outfit catalogue contains duplicate outfit identifiers.")
    available_files = {path.stem for path in directory.glob("*.mare") if path.name != "catalogue.mare"}
    if set(listed_outfits) != available_files:
        missing = sorted(set(listed_outfits).difference(available_files))
        unlisted = sorted(available_files.difference(listed_outfits))
        raise ValueError(f"Outfit catalogue/file mismatch; missing: {missing}; unlisted: {unlisted}.")
    outfits = {}
    for outfit_id in listed_outfits:
        path = directory / f"{outfit_id}.mare"
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise RuntimeError(f"Unable to load outfit data from {path}: {error}") from error
        if record.get("format") != "MARE_OUTFIT" or record.get("version") != 1:
            raise ValueError(f"Unsupported outfit data format in {path}.")
        if record.get("id") != outfit_id or outfit_id in outfits:
            raise ValueError(f"Invalid or duplicate outfit identifier {outfit_id!r}.")
        if not str(record.get("name", "")).strip() or not str(record.get("category", "")).strip():
            raise ValueError(f"Outfit {outfit_id!r} has no name or category.")
        if "space" not in record or "price" not in record or "detail" not in record:
            raise ValueError(f"Outfit {outfit_id!r} must define space, price and detail.")
        try:
            space = float(record["space"])
            price = int(record["price"])
            costs = float(record.get("costs", 0.0))
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError(f"Outfit {outfit_id!r} has invalid numeric attributes.") from error
        if not math.isfinite(space) or not math.isfinite(costs):
            raise ValueError(f"Outfit {outfit_id!r} has non-finite numeric attributes.")
        try:
            resale_fraction = float(record["resale_fraction"])
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            raise ValueError(f"Outfit {outfit_id!r} must define a resale fraction.") from error
        if not math.isfinite(resale_fraction):
            raise ValueError(f"Outfit {outfit_id!r} has a non-finite resale fraction.")
        if not isinstance(record.get("properties", {}), dict):
            raise ValueError(f"Outfit {outfit_id!r} has invalid fitting properties.")
        install_limit = record.get("install_limit", 1)
        if install_limit is not None:
            try:
                install_limit = int(install_limit)
            except (TypeError, ValueError, OverflowError) as error:
                raise ValueError(f"Outfit {outfit_id!r} has an invalid installation limit.") from error
            if install_limit < 1:
                raise ValueError(f"Outfit {outfit_id!r} has an invalid installation limit.")
        exclusive_group = record.get("exclusive_group")
        if exclusive_group is not None and (not isinstance(exclusive_group, str) or not exclusive_group.strip()):
            raise ValueError(f"Outfit {outfit_id!r} has an invalid exclusive group.")
        if "capacity_exempt" in record and not isinstance(record["capacity_exempt"], bool):
            raise ValueError(f"Outfit {outfit_id!r} has an invalid capacity-exempt flag.")
        record["space"] = space if space < 0.0 else (0.0 if record.get("capacity_exempt", False) else space)
        record["price"] = price
        record["costs"] = costs
        record["resale_fraction"] = resale_fraction
        record["install_limit"] = None if install_limit is None else int(install_limit)
        outfits[outfit_id] = record
    outfits.update(ships_boat_outfits())
    declared_refits = list(catalogue.get("refits", []))
    if len(declared_refits) != len(set(declared_refits)):
        raise ValueError("The outfit catalogue contains duplicate refit identifiers.")
    actual_refits = {outfit_id for outfit_id, record in outfits.items() if record.get("category") == "refit"}
    if set(declared_refits) != actual_refits:
        raise ValueError("The outfit catalogue refit list does not match its refit definitions.")
    upgrade_keys = [record.get("upgrade_key") for record in outfits.values() if record.get("category") == "refit"]
    if any(not isinstance(key, str) or not key.strip() for key in upgrade_keys):
        raise ValueError("Every refit must define an upgrade_key.")
    if len(upgrade_keys) != len(set(upgrade_keys)):
        raise ValueError("Refit definitions contain duplicate upgrade keys.")
    for record in outfits.values():
        if record.get("category") == "refit":
            try:
                base_price = int(record.get("base_price", record["price"]))
                price_step = int(record.get("price_step", 0))
            except (TypeError, ValueError, OverflowError) as error:
                raise ValueError(f"Refit {record['id']!r} has invalid pricing parameters.") from error
            record["base_price"] = base_price
            record["price_step"] = price_step
    option_names = {"hull_form": "HULL_FORMS", "hull_finish": "HULL_FINISHES",
                    "sail_design": "SAIL_DESIGNS", "sail_type": "SAIL_TYPES",
                    "flag_design": "FLAG_DESIGNS", "cannon_type": "CANNON_TYPES",
                    "cannon_mount": "CANNON_MOUNTS", "ships_boat": "SHIPS_BOATS", "visual_upgrade": "VISUAL_UPGRADES"}
    data = {"DEFAULT_SHIP_CUSTOMISATION": dict(catalogue["default_ship_customisation"]),
            "CUSTOMISATION_CATEGORIES": list(catalogue["customisation_categories"])}
    for category, dictionary_name in option_names.items():
        values = {}
        for record in outfits.values():
            if record.get("category") == category:
                if record["name"] in values:
                    raise ValueError(f"Duplicate outfit name {record['name']!r} in category {category!r}.")
                properties = dict(record.get("properties", {}))
                properties["resale_fraction"] = record["resale_fraction"]
                properties["costs"] = record["costs"]
                values[record["name"]] = properties
        data[dictionary_name] = values
    for category, option in data["DEFAULT_SHIP_CUSTOMISATION"].items():
        if category not in option_names or option not in data[option_names[category]]:
            raise ValueError(f"The default ship fitting {category!r}: {option!r} is not defined in the outfit catalogue.")
    known_outfitter_keys = set(option_names)
    known_outfitter_keys.update(record.get("upgrade_key") for record in outfits.values() if record.get("category") == "refit")
    for group, keys in catalogue.get("outfitter_categories", []):
        if keys is not None and any(key not in known_outfitter_keys for key in keys):
            raise ValueError(f"Outfitter group {group!r} references an unknown fitting key.")
    return catalogue, outfits, data


OUTFIT_CATALOGUE, OUTFIT_DEFINITIONS, SHIP_FITTING_DATA = load_outfit_catalogue()
OUTFIT_BY_CATEGORY_AND_NAME = {
    (record.get("category"), record.get("name")): record
    for record in OUTFIT_DEFINITIONS.values()
}
OUTFIT_UPGRADES = {
    record["upgrade_key"]: record
    for record in OUTFIT_DEFINITIONS.values()
    if record.get("category") == "refit"
}
OUTFITTER_CATEGORIES = tuple(
    (name, tuple(fitting_keys) if fitting_keys is not None else None)
    for name, fitting_keys in OUTFIT_CATALOGUE["outfitter_categories"]
)


def outfit_option(category, name):
    return OUTFIT_BY_CATEGORY_AND_NAME.get((category, name), {})


def outfit_upgrade(upgrade_key):
    return OUTFIT_UPGRADES.get(str(upgrade_key), {})


def outfit_upgrade_space(upgrade_key):
    return float(outfit_upgrade(upgrade_key).get("space", 0.0))


def outfit_upgrade_cost(upgrade_key, level=0):
    definition = outfit_upgrade(upgrade_key)
    if not definition:
        return 0
    return int(definition.get("base_price", definition.get("price", 0))
               + max(0, int(level)) * int(definition.get("price_step", 0)))
