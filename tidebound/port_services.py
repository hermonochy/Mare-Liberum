import hashlib

from .world_data import PORT_SERVICE_CONFIG, PORT_SERVICE_DATA, FACTION_SETTINGS


PORT_SERVICE_KEYS = tuple(PORT_SERVICE_CONFIG["PORT_SERVICE_KEYS"])
PORT_SERVICE_LABELS = dict(PORT_SERVICE_CONFIG["PORT_SERVICE_LABELS"])
PORT_SERVICE_PROSPERITY_MINIMUMS = dict(PORT_SERVICE_CONFIG["PORT_SERVICE_PROSPERITY_MINIMUMS"])
FACTION_SERVICE_RATES = PORT_SERVICE_CONFIG["FACTION_SERVICE_RATES"]
SHIPYARD_STOCK_TIERS = tuple((int(tier), tuple(ships)) for tier, ships in PORT_SERVICE_CONFIG["SHIPYARD_STOCK_TIERS"])
SHIPYARD_TIER_PROSPERITY = tuple(PORT_SERVICE_CONFIG["SHIPYARD_TIER_PROSPERITY"])
SHIPYARD_TIER_CHANCES = tuple(PORT_SERVICE_CONFIG["SHIPYARD_TIER_CHANCES"])
SHIPYARD_FACTION_RESTRICTIONS = {
    faction: set(ships) for faction, ships in PORT_SERVICE_CONFIG["SHIPYARD_FACTION_RESTRICTIONS"].items()
}
OUTFITTER_CATEGORY_PROSPERITY = dict(PORT_SERVICE_CONFIG["OUTFITTER_CATEGORY_PROSPERITY"])
DEFAULT_PROSPERITY_RANGES = PORT_SERVICE_CONFIG["DEFAULT_PROSPERITY_RANGES"]
PORT_ROYAL_NAME = PORT_SERVICE_CONFIG["PORT_ROYAL_NAME"]
DERELICT_NAME_TOKENS = tuple(PORT_SERVICE_CONFIG["DERELICT_NAME_TOKENS"])
SHIPYARD_TIER_5_FACTIONS = set(PORT_SERVICE_CONFIG["SHIPYARD_TIER_5_FACTIONS"])
OUTFITTER_OPPORTUNITIES = PORT_SERVICE_CONFIG["OUTFITTER_OPPORTUNITIES"]
OUTFITTER_FLAGS_FACTIONS = set(PORT_SERVICE_CONFIG["OUTFITTER_FLAGS_FACTIONS"])


def stable_roll(*parts):
    value = "|".join(str(part) for part in parts).encode("utf-8")
    digest = hashlib.blake2s(value, digest_size=4).digest()
    return int.from_bytes(digest, "big") / 4294967295.0


def _port_profile(port_name, faction):
    profile = PORT_SERVICE_DATA.get(port_name)
    if isinstance(profile, dict) and profile.get("faction") == faction:
        return profile
    return None


def default_local_prosperity(port_name, faction):
    profile = _port_profile(port_name, faction)
    if profile is not None:
        return float(profile["prosperity"])
    lowered = port_name.lower()
    if any(token in lowered for token in DERELICT_NAME_TOKENS):
        return 0.0
    if port_name == PORT_ROYAL_NAME:
        return 100.0
    low, high = DEFAULT_PROSPERITY_RANGES.get(faction, DEFAULT_PROSPERITY_RANGES[FACTION_SETTINGS["DEFAULT_FACTION"]])
    return round(low + stable_roll(port_name, faction, "prosperity") * (high - low), 1)


def default_service_profile(port_name, faction, prosperity):
    profile = _port_profile(port_name, faction)
    if profile is not None:
        return normalise_services(profile["services"])
    if port_name == PORT_ROYAL_NAME:
        return {service: True for service in PORT_SERVICE_KEYS}
    lowered = port_name.lower()
    if any(token in lowered for token in DERELICT_NAME_TOKENS):
        return {service: False for service in PORT_SERVICE_KEYS}
    rates = FACTION_SERVICE_RATES.get(faction, FACTION_SERVICE_RATES[FACTION_SETTINGS["DEFAULT_FACTION"]])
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
        return [SHIPYARD_STOCK_TIERS[0][1][0]]
    result = []
    for tier, (_, ships) in enumerate(SHIPYARD_STOCK_TIERS):
        if tier > highest_tier:
            break
        result.extend(ship for ship in ships if ship not in restrictions)
    return list(dict.fromkeys(result))


def shipyard_stock_for(port_name, faction, prosperity):
    prosperity = max(0.0, min(100.0, float(prosperity)))
    profile = _port_profile(port_name, faction)
    if profile is not None and abs(float(profile["prosperity"]) - prosperity) < 0.05:
        return list(profile["ship_stock"])
    highest_tier = 0
    for tier in range(1, len(SHIPYARD_STOCK_TIERS)):
        if prosperity < SHIPYARD_TIER_PROSPERITY[tier]:
            break
        chance = SHIPYARD_TIER_CHANCES[tier]
        if tier == 5 and faction not in SHIPYARD_TIER_5_FACTIONS:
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
    return result or [SHIPYARD_STOCK_TIERS[0][1][0]]


def outfitter_categories_for(port_name, faction, prosperity):
    prosperity = max(0.0, min(100.0, float(prosperity)))
    profile = _port_profile(port_name, faction)
    if profile is not None and abs(float(profile["prosperity"]) - prosperity) < 0.05:
        return list(profile["outfitter_categories"])
    if port_name == PORT_ROYAL_NAME:
        return ["Hull", "Weapons", "Sails", "Crew & Oars", "Cargo & Handling", "Flags & Colours", "Deck Appearance"]
    categories = ["Hull", "Sails", "Cargo & Handling"]
    for category, opportunity in OUTFITTER_OPPORTUNITIES.items():
        if prosperity < OUTFITTER_CATEGORY_PROSPERITY[category]:
            continue
        chance = opportunity["favoured_chance"] if faction in opportunity.get("favoured", ()) else opportunity["default"]
        if stable_roll(port_name, faction, f"outfitter-{category}") < chance:
            categories.append(category)
    return categories


def filter_outfitter_categories(categories, faction, prosperity):
    prosperity = max(0.0, min(100.0, float(prosperity)))
    result = []
    for category in categories:
        if category not in OUTFITTER_CATEGORY_PROSPERITY:
            continue
        if prosperity < OUTFITTER_CATEGORY_PROSPERITY[category]:
            continue
        if category == "Flags & Colours" and faction not in OUTFITTER_FLAGS_FACTIONS:
            continue
        result.append(category)
    return result
