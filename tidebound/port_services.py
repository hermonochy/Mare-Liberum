import hashlib


PORT_SERVICE_KEYS = (
    "trade",
    "job_board",
    "special_jobs",
    "shipyard",
    "outfitter",
    "repairs",
)

PORT_SERVICE_LABELS = {
    "trade": "Trade market",
    "job_board": "Job board",
    "special_jobs": "Special commissions",
    "shipyard": "Shipyard",
    "outfitter": "Outfitter",
    "repairs": "Repairs",
}

PORT_SERVICE_PROSPERITY_MINIMUMS = {
    "trade": 10.0,
    "job_board": 18.0,
    "special_jobs": 32.0,
    "shipyard": 12.0,
    "outfitter": 18.0,
    "repairs": 12.0,
}

FACTION_SERVICE_RATES = {
    "British Crown": {
        "trade": 0.93, "job_board": 0.96, "special_jobs": 0.64,
        "shipyard": 0.76, "outfitter": 0.79, "repairs": 0.92,
    },
    "Spanish Crown": {
        "trade": 0.91, "job_board": 0.95, "special_jobs": 0.60,
        "shipyard": 0.73, "outfitter": 0.75, "repairs": 0.90,
    },
    "French Crown": {
        "trade": 0.92, "job_board": 0.95, "special_jobs": 0.62,
        "shipyard": 0.72, "outfitter": 0.77, "repairs": 0.89,
    },
    "Merchant League": {
        "trade": 0.98, "job_board": 0.97, "special_jobs": 0.48,
        "shipyard": 0.58, "outfitter": 0.71, "repairs": 0.83,
    },
    "Pirate Brotherhood": {
        "trade": 0.82, "job_board": 0.89, "special_jobs": 0.73,
        "shipyard": 0.61, "outfitter": 0.72, "repairs": 0.67,
    },
    "Independent": {
        "trade": 0.84, "job_board": 0.91, "special_jobs": 0.40,
        "shipyard": 0.43, "outfitter": 0.50, "repairs": 0.62,
    },
}

SHIPYARD_STOCK_TIERS = (
    (0, ("Launch",)),
    (1, ("Cutter", "Yawl", "Sloop")),
    (2, ("Schooner", "Xebec", "Brigantine")),
    (3, ("Brig", "Corvette", "Barque", "Merchantman")),
    (4, ("Carrack", "Galleon", "East Indiaman", "Frigate")),
    (5, ("Ship of the Line",)),
)

SHIPYARD_TIER_PROSPERITY = (0.0, 20.0, 38.0, 52.0, 68.0, 82.0)
SHIPYARD_TIER_CHANCES = (1.0, 0.98, 0.80, 0.66, 0.43, 0.38)

SHIPYARD_FACTION_RESTRICTIONS = {
    "Merchant League": {"Frigate", "Ship of the Line"},
    "Pirate Brotherhood": {"Ship of the Line"},
    "Independent": {"Frigate", "Ship of the Line"},
}

OUTFITTER_CATEGORY_PROSPERITY = {
    "Hull": 0.0,
    "Sails": 0.0,
    "Cargo & Handling": 0.0,
    "Weapons": 34.0,
    "Crew & Oars": 42.0,
    "Flags & Colours": 58.0,
    "Deck Appearance": 66.0,
}


def stable_roll(*parts):
    value = "|".join(str(part) for part in parts).encode("utf-8")
    digest = hashlib.blake2s(value, digest_size=4).digest()
    return int.from_bytes(digest, "big") / 4294967295.0


def default_local_prosperity(port_name, faction):
    lowered = port_name.lower()
    if any(token in lowered for token in ("abandoned", "derelict", "ruined", "forsaken")):
        return 0.0
    ranges = {
        "British Crown": (42.0, 88.0),
        "Spanish Crown": (36.0, 84.0),
        "French Crown": (38.0, 84.0),
        "Merchant League": (48.0, 94.0),
        "Pirate Brotherhood": (24.0, 78.0),
        "Independent": (16.0, 80.0),
    }
    if port_name == "Port Royal":
        return 100.0
    low, high = ranges.get(faction, ranges["Independent"])
    return round(low + stable_roll(port_name, faction, "prosperity") * (high - low), 1)


def default_service_profile(port_name, faction, prosperity):
    if port_name == "Port Royal":
        return {service: True for service in PORT_SERVICE_KEYS}
    lowered = port_name.lower()
    if any(token in lowered for token in ("abandoned", "derelict", "ruined", "forsaken")):
        return {service: False for service in PORT_SERVICE_KEYS}
    rates = FACTION_SERVICE_RATES.get(faction, FACTION_SERVICE_RATES["Independent"])
    prosperity_factor = 0.84 + max(0.0, min(100.0, float(prosperity))) * 0.0016
    result = {}
    for service in PORT_SERVICE_KEYS:
        chance = min(0.99, rates[service] * prosperity_factor)
        result[service] = stable_roll(port_name, faction, service) < chance
    return result


def normalise_services(value):
    if isinstance(value, dict):
        source = value
    elif isinstance(value, str):
        source = {value: True}
    elif isinstance(value, (list, tuple, set, frozenset)):
        source = {name: True for name in value}
    else:
        source = {}
    aliases = {"special_missions": "special_jobs", "commissions": "special_jobs", "jobs": "job_board"}
    result = {service: False for service in PORT_SERVICE_KEYS}
    for raw_name, enabled in source.items():
        name = aliases.get(str(raw_name).strip().lower(), str(raw_name).strip().lower())
        if name in result:
            result[name] = bool(enabled)
    return result


def normalise_ship_stock(values, faction):
    if values is None:
        return None
    if isinstance(values, str):
        values = [values]
    requested = {str(value).strip() for value in values}
    restrictions = SHIPYARD_FACTION_RESTRICTIONS.get(faction, set())
    requested.difference_update(restrictions)
    highest_tier = -1
    for tier, ships in enumerate(SHIPYARD_STOCK_TIERS):
        if any(ship in requested for ship in ships[1]):
            highest_tier = max(highest_tier, tier)
    if highest_tier < 0:
        return ["Launch"]
    result = []
    for tier, (_, ships) in enumerate(SHIPYARD_STOCK_TIERS):
        if tier > highest_tier:
            break
        result.extend(ship for ship in ships if ship not in restrictions)
    return list(dict.fromkeys(result))


def shipyard_stock_for(port_name, faction, prosperity):
    prosperity = max(0.0, min(100.0, float(prosperity)))
    highest_tier = 0
    for tier in range(1, len(SHIPYARD_STOCK_TIERS)):
        if prosperity < SHIPYARD_TIER_PROSPERITY[tier]:
            break
        chance = SHIPYARD_TIER_CHANCES[tier]
        if tier == 5 and faction not in {"British Crown", "Spanish Crown", "French Crown"}:
            break
        if stable_roll(port_name, faction, f"shipyard-tier-{tier}") < chance:
            highest_tier = tier
        else:
            break
    restrictions = SHIPYARD_FACTION_RESTRICTIONS.get(faction, set())
    result = []
    for tier, (_, ships) in enumerate(SHIPYARD_STOCK_TIERS):
        if tier > highest_tier:
            break
        result.extend(ship for ship in ships if ship not in restrictions)
    return result or ["Launch"]


def outfitter_categories_for(port_name, faction, prosperity):
    prosperity = max(0.0, min(100.0, float(prosperity)))
    if port_name == "Port Royal":
        return ["Hull", "Weapons", "Sails", "Crew & Oars", "Cargo & Handling", "Flags & Colours", "Deck Appearance"]
    categories = ["Hull", "Sails", "Cargo & Handling"]
    opportunities = {
        "Weapons": 0.92 if faction in {"British Crown", "Spanish Crown", "French Crown", "Pirate Brotherhood"} else 0.58,
        "Crew & Oars": 0.78,
        "Flags & Colours": 0.82 if faction in {"British Crown", "Spanish Crown", "French Crown", "Merchant League"} else 0.30,
        "Deck Appearance": 0.70,
    }
    for category, chance in opportunities.items():
        if prosperity < OUTFITTER_CATEGORY_PROSPERITY[category]:
            continue
        if stable_roll(port_name, faction, f"outfitter-{category}") < chance:
            categories.append(category)
    return categories


def filter_outfitter_categories(categories, faction, prosperity):
    prosperity = max(0.0, min(100.0, float(prosperity)))
    restricted_factions = {"Pirate Brotherhood", "British Crown", "Spanish Crown", "French Crown", "Merchant League"}
    result = []
    for category in categories:
        if category not in OUTFITTER_CATEGORY_PROSPERITY:
            continue
        if prosperity < OUTFITTER_CATEGORY_PROSPERITY[category]:
            continue
        if category == "Flags & Colours" and faction not in restricted_factions:
            continue
        result.append(category)
    return result
