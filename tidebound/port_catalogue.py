from .world_data import PORT_CATALOGUE_DATA


SHIPYARD_CATEGORIES = tuple(
    (name, tuple(ship_types) if ship_types is not None else None)
    for name, ship_types in PORT_CATALOGUE_DATA["SHIPYARD_CATEGORIES"]
)
OUTFITTER_CATEGORIES = tuple(
    (name, tuple(fitting_keys) if fitting_keys is not None else None)
    for name, fitting_keys in PORT_CATALOGUE_DATA["OUTFITTER_CATEGORIES"]
)

SHIPYARD_CATEGORY_BY_CLASS = {
    ship_type: category
    for category, ship_types in SHIPYARD_CATEGORIES
    if ship_types is not None
    for ship_type in ship_types
}

OUTFITTER_CATEGORY_BY_FITTING = {
    fitting_key: category
    for category, fitting_keys in OUTFITTER_CATEGORIES
    if fitting_keys is not None
    for fitting_key in fitting_keys
}


def shipyard_category_for(ship_type):
    return SHIPYARD_CATEGORY_BY_CLASS.get(ship_type, "Other")


def outfitter_category_for(fitting_key):
    return OUTFITTER_CATEGORY_BY_FITTING.get(fitting_key, "Other")


def filter_ship_types(ship_types, category):
    if category == "All Ships":
        return list(ship_types)
    return [ship_type for ship_type in ship_types if shipyard_category_for(ship_type) == category]


def filter_outfitter_items(items, category):
    if category == "All Fittings":
        return list(items)
    return [item for item in items if item.get("group") == category]
