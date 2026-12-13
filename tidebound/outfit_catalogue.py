import json
from pathlib import Path


OUTFIT_DATA_DIRECTORY = Path(__file__).resolve().parent.parent / "outfits"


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
        space = float(record["space"])
        price = int(record["price"])
        if space < 0 or price < 0:
            raise ValueError(f"Outfit {outfit_id!r} has negative capacity usage or price.")
        if not isinstance(record.get("properties", {}), dict):
            raise ValueError(f"Outfit {outfit_id!r} has invalid fitting properties.")
        record["space"] = space
        record["price"] = price
        outfits[outfit_id] = record
    if set(catalogue.get("refits", [])).difference(outfits):
        raise ValueError("The outfit catalogue references missing refit definitions.")
    option_names = {"hull_form": "HULL_FORMS", "hull_finish": "HULL_FINISHES",
                    "sail_design": "SAIL_DESIGNS", "sail_type": "SAIL_TYPES",
                    "flag_design": "FLAG_DESIGNS", "cannon_type": "CANNON_TYPES",
                    "cannon_mount": "CANNON_MOUNTS", "visual_upgrade": "VISUAL_UPGRADES"}
    data = {"DEFAULT_SHIP_CUSTOMISATION": dict(catalogue["default_ship_customisation"]),
            "CUSTOMISATION_CATEGORIES": list(catalogue["customisation_categories"])}
    for category, dictionary_name in option_names.items():
        values = {}
        for record in outfits.values():
            if record.get("category") == category:
                if record["name"] in values:
                    raise ValueError(f"Duplicate outfit name {record['name']!r} in category {category!r}.")
                values[record["name"]] = dict(record.get("properties", {}))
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
