from .ship_fittings import CUSTOMISATION_CATEGORIES
from .outfit_catalogue import outfit_option, outfit_upgrade_space
from .ships import ship_outfit_capacity, ship_outfit_usage


def outfitter_detail_lines(selected_item, ship):
    upgrades = ship.get("upgrades", {}) or {}
    customisation = ship.get("customisation", {}) or {}
    loadout = ship.get("cannon_loadout", {}) or {}
    capacity = ship_outfit_capacity(ship.get("type", "Sloop"))
    used = ship_outfit_usage(ship.get("type", "Sloop"), upgrades, customisation, loadout)
    remaining = capacity - used
    values = [
        f"Installed on: {ship.get('name', 'Vessel')} ({ship.get('type', 'Unknown class')})",
        f"Outfit capacity: {used:.1f}/{capacity:.1f} used; {max(0.0, remaining):.1f} remains",
    ]
    item_kind = selected_item.get("kind", "upgrade")
    if item_kind == "customisation":
        category_titles = {key: title for key, title, _ in CUSTOMISATION_CATEGORIES}
        category = selected_item.get("category", "")
        option = selected_item.get("option", "Unknown fitting")
        values.extend((
            f"Category: {category_titles.get(category, category.replace('_', ' ').title())}",
            f"Fitting: {option}",
            f"Outfit space: {float(selected_item.get('space', outfit_option(category, option).get('space', 0.0))):.1f}",
            "Already installed" if selected_item.get("installed", False) else f"Installation: {int(selected_item.get('cost', 0)):,} gold",
        ))
    elif item_kind == "cannon_pair":
        cannon_type = selected_item.get("cannon_type", "Cannon")
        source_type = selected_item.get("source_type")
        values.extend((
            f"Cannon type: {cannon_type}",
            f"Replacement: {source_type}" if source_type else "No compatible pair available to replace",
            f"Outfit-space change: {float(selected_item.get('space_delta', 0.0)):+.1f}",
            f"Installation: {int(selected_item.get('cost', 0)):,} gold",
        ))
    elif item_kind == "upgrade":
        level = int(selected_item.get("level", 0))
        space = float(selected_item.get("space", outfit_upgrade_space(selected_item.get("key", ""))))
        values.extend((
            f"Installed quantity: {level}",
            f"Outfit space per fitting: {space:.1f}",
            f"Next installation: {int(selected_item.get('cost', 0)):,} gold",
        ))
    else:
        values.append(str(selected_item.get("detail", "A shipwright's fitting.")))
    return values
