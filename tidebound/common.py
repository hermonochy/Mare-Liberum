import math
import random
import sys
from functools import lru_cache

import pygame

from .config import *
from .ships import (can_carry_boat, generate_ship_name, is_ships_boat, pulls_oars, max_broadside_guns, ship_crew_limits,
                    normalise_ship_crew, ship_rower_count, ship_outfit_capacity,
                    ship_outfit_usage, ship_outfit_space_remaining, ship_outfit_max_additional_upgrade_count,
                    ship_weekly_running_cost)
from .ship_fittings import (
    CANNON_MOUNTS, CANNON_TYPES, CUSTOMISATION_CATEGORIES, DEFAULT_SHIP_CUSTOMISATION,
    FLAG_DESIGNS, HULL_FINISHES, HULL_FORMS, NO_BOAT, OUTFIT_UPGRADES, SAIL_DESIGNS, SAIL_TYPES, VISUAL_UPGRADES,
    default_ship_customisation, normalise_ship_customisation, ship_customisation_effects,
    ship_customisation_price, ship_fitting_available,
)
from .outfit_catalogue import outfit_upgrade_cost, outfit_upgrade_space, outfit_option, outfit_upgrade
from .geometry import *
from .models import *
from .mission_system import AskNode, ChoiceNode, CommandNode, GotoNode, LabelNode, TextNode, OptionNode, load_missions
from .mission_events import load_mission_events
from .ship_armament import cannon_pair_capacity, cannon_loadout_sequence, cannon_replacement_type, cannon_type_for_gun, default_cannon_loadout, normalise_cannon_loadout, cannon_deck_offsets
from .ship_quality import NPC_TO_PLAYER_DAMAGE_SCALE, default_ship_quality, normalise_ship_quality, roll_ship_quality, roll_npc_cannon_type, ship_damage_quality, ship_reload_quality, ship_aim_quality, ship_hull_quality, ship_quality_description
from .dialogue import Conversation
from .ship_attributes import DEFAULT_CONDUCT, attributes_for_role, describe_attributes, parse_attributes


def load_font(name, scale=1.0):
    face, size = FONT_FACES[name]
    return pygame.font.Font(str(FONT_DIRECTORY / face), max(MINIMUM_FONT_SIZE, round(size * scale)))


def fit_text_surface(font, value, color, max_width, max_height):
    """Render a single-line label scaled down just enough to stay in its UI area. The surface is shared: do not draw on it."""
    return _fitted_text(font, str(value), tuple(color), max(1, int(max_width)), max(1, int(max_height)))


@lru_cache(maxsize=600)
def _fitted_text(font, value, color, max_width, max_height):
    rendered = font.render(value, True, color)
    if rendered.get_width() <= max_width and rendered.get_height() <= max_height:
        return rendered
    ratio = min(max_width / max(1, rendered.get_width()), max_height / max(1, rendered.get_height()), 1.0)
    size = (max(1, int(rendered.get_width() * ratio)), max(1, int(rendered.get_height() * ratio)))
    return pygame.transform.smoothscale(rendered, size)


def format_gold(value):
    try:
        amount = int(round(float(value)))
    except (TypeError, ValueError, OverflowError):
        amount = 0
    return f"{amount:,}"


def sentence_case(text):
    """Only the first letter made large, so that names further along keep theirs."""
    return text[:1].upper() + text[1:]
