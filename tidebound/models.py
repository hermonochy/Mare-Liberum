from .ship_fittings import default_ship_customisation
from .ship_quality import default_ship_quality, veteran_ship_quality
from .port_services import default_local_prosperity, default_service_profile, port_profile_for, normalise_services, normalise_ship_stock

import math
from dataclasses import dataclass, field


def _normalise_model_crew(ship_type, crew):
    from .ships import normalise_ship_crew
    return normalise_ship_crew(ship_type, crew)



@dataclass
class Port:
    name: str
    x: float
    y: float
    shore_x: float
    shore_y: float
    exit_heading: float
    description: str
    region: str = ""
    faction: str = ""
    cannon_count: int = -1
    services: dict | list | tuple | set | None = None
    local_prosperity: float = -1.0
    ship_stock: list | tuple | set | None = None
    outfitter_categories: list | tuple | set | None = None
    harbour: str = ""
    service_profile_faction: str = field(default="", init=False, repr=False)
    services_authored: bool = field(default=False, init=False, repr=False)
    prosperity_authored: bool = field(default=False, init=False, repr=False)
    ship_stock_authored: bool = field(default=False, init=False, repr=False)
    outfitter_categories_authored: bool = field(default=False, init=False, repr=False)

    def __post_init__(self):
        profile = port_profile_for(self.name)
        try:
            count = int(self.cannon_count)
        except (TypeError, ValueError):
            count = -1
        if count < 0:
            count = int(profile.get("cannon_count", 0)) if profile else 0
        self.cannon_count = max(0, min(15, count))
        self.harbour = str(self.harbour or (profile or {}).get("harbour", ""))
        self.services_authored = self.services is not None
        try:
            prosperity = float(self.local_prosperity)
            self.prosperity_authored = prosperity >= 0.0
        except (TypeError, ValueError):
            prosperity = -1.0
            self.prosperity_authored = False
        self.ship_stock_authored = self.ship_stock is not None
        self.outfitter_categories_authored = self.outfitter_categories is not None
        if self.prosperity_authored:
            self.local_prosperity = max(0.0, min(100.0, prosperity))
        else:
            self.local_prosperity = default_local_prosperity(self.name, self.faction)
        if self.services_authored:
            self.services = normalise_services(self.services)
        else:
            self.services = default_service_profile(self.name, self.faction, self.local_prosperity)
        if self.ship_stock_authored:
            self.ship_stock = normalise_ship_stock(self.ship_stock, self.faction)
        if self.outfitter_categories_authored:
            values = [self.outfitter_categories] if isinstance(self.outfitter_categories, str) else self.outfitter_categories
            self.outfitter_categories = list(dict.fromkeys(str(value) for value in values))
        self.service_profile_faction = self.faction

    def refresh_service_profile(self):
        if self.faction == self.service_profile_faction:
            return
        if not self.prosperity_authored:
            self.local_prosperity = default_local_prosperity(self.name, self.faction)
        if not self.services_authored:
            self.services = default_service_profile(self.name, self.faction, self.local_prosperity)
        if self.ship_stock_authored:
            self.ship_stock = normalise_ship_stock(self.ship_stock, self.faction)
        self.service_profile_faction = self.faction

@dataclass
class Reef:
    name: str
    polygon: list
    center_x: float
    center_y: float
    radius_x: float
    radius_y: float
    bounds: tuple


class Vessel:
    """What every ship other than the flagship has in common. Her orders are described in mixins/orders.py."""

    # When she may next fight side by side, and when she was last in action. See mixins/broadsides.py. Not saved.
    next_engagement = 0.0
    in_action_since = -math.inf

    def __post_init__(self):
        self.crew = _normalise_model_crew(self.ship_type, self.crew)
        self.crew_morale = max(0.0, min(100.0, float(self.crew_morale)))
        self.crew_loyalty = max(0.0, min(100.0, float(self.crew_loyalty)))

    def has(self, attribute):
        return attribute in self.attributes

    def give_attributes(self, attributes):
        self.attributes = list(attributes)
        if self.has("veteran"):
            self.quality = veteran_ship_quality(self.quality)
            self.crew_morale = max(self.crew_morale, 88.0)
            self.crew_loyalty = max(self.crew_loyalty, 85.0)
        return self


@dataclass
class PirateShip(Vessel):
    name: str
    x: float
    y: float
    heading: float = 0.0
    hull: int = 6
    max_hull: int = 6
    vx: float = 0.0
    vy: float = 0.0
    cooldown: float = 1.0
    side_choice: int = 1
    dead: bool = False
    wander: float = 0.0
    mission_id: str = ""
    objective_target: bool = False
    ship_type: str = "Sloop"
    npc_target_name: str = ""
    fleet_id: str = ""
    commander_name: str = ""
    formation_slot: int = 0
    fleet_morale: float = 1.0
    retreating: bool = False
    fleet_size: int = 1
    player_attitude: str = "hostile"
    player_incident_recorded: bool = False
    player_provoked: bool = False
    sinking: bool = False
    sink_elapsed: float = 0.0
    sink_cause: str = ""
    hit_flash: float = 0.0
    damage_marks: list = field(default_factory=list)
    event_id: str = ""
    gun_count: int = 3
    reload_seconds: float = 2.8
    cannon_type: str = "Standard Culverins"
    quality: dict = field(default_factory=default_ship_quality)
    faction: str = ""
    scripted_mission_target: bool = False
    mission_target: str = ""
    bounty_reward: int = 0
    temporary_seconds: float = 0.0
    temporary_owner: str = ""
    oars_deployed: bool = False
    sail_setting: float = 0.7
    retreat_course: float | None = None
    disabled: bool = False
    crew: int | None = None
    crew_morale: float = 65.0
    crew_loyalty: float = 65.0
    boarding_loot: list = field(default_factory=list)
    boarding_loot_generated: bool = False
    npc_boarding_target_name: str = ""
    npc_boarding_timer: float = 0.0
    npc_rescue_target_name: str = ""
    attributes: list = field(default_factory=list)
    running_from: str = ""
    search_point: list = field(default_factory=list)
    post: list = field(default_factory=list)
    crippled_grace: float = 0.0
    orders: dict = field(default_factory=dict)
    scripted: bool = False
    attitude_settled: bool = False
    hail_memory: dict = field(default_factory=dict)


@dataclass
class FleetShip(Vessel):
    name: str
    ship_type: str
    x: float
    y: float
    heading: float
    hull: int
    max_hull: int
    vx: float = 0.0
    vy: float = 0.0
    cooldown: float = 1.0
    anchor_x: float = 0.0
    anchor_y: float = 0.0
    upgrades: dict = field(default_factory=lambda: {"cannons": 0, "hull": 0, "rigging": 0, "rudder": 0, "cargo": 0})
    sinking: bool = False
    sink_elapsed: float = 0.0
    sink_cause: str = ""
    hit_flash: float = 0.0
    damage_marks: list = field(default_factory=list)
    customisation: dict = field(default_factory=default_ship_customisation)
    cannon_loadout: dict = field(default_factory=dict)
    quality: dict = field(default_factory=default_ship_quality)
    mission_support_for: str = ""
    left_at_anchor: bool = False
    parked_port: str = ""
    oars_deployed: bool = False
    sail_setting: float = 0.7
    disabled: bool = False
    crew: int | None = None
    crew_morale: float = 65.0
    crew_loyalty: float = 65.0
    fleet_order: str = ""
    player_incident_recorded: bool = False
    boarding_loot: list = field(default_factory=list)
    boarding_loot_generated: bool = False
    attributes: list = field(default_factory=list)
    crippled_grace: float = 0.0
    orders: dict = field(default_factory=dict)


@dataclass
class TrafficShip(Vessel):
    name: str
    role: str
    ship_type: str
    x: float
    y: float
    heading: float
    destination: str
    hull: int = 5
    max_hull: int = 5
    vx: float = 0.0
    vy: float = 0.0
    wander: float = 0.0
    collision_bump_cooldown: float = 0.0
    combat_target_name: str = ""
    combat_cooldown: float = 0.0
    fleet_id: str = ""
    commander_name: str = ""
    formation_slot: int = 0
    fleet_morale: float = 1.0
    retreating: bool = False
    fleet_size: int = 1
    hostile_to_player: bool = False
    faction: str = ""
    player_attitude: str = "neutral"
    player_provoked: bool = False
    player_incident_recorded: bool = False
    berth_port: str = ""
    berth_slot: int = -1
    port_dwell: float = 0.0
    route_kind: str = ""
    route_plan: list = field(default_factory=list)
    route_index: int = 0
    route_wait: float = 0.0
    port_queue_wait: float = 0.0
    trade_good: str = ""
    trade_cargo: int = 0
    oars_deployed: bool = False
    sail_setting: float = 0.7
    retreat_course: float | None = None
    sinking: bool = False
    sink_elapsed: float = 0.0
    sink_cause: str = ""
    hit_flash: float = 0.0
    damage_marks: list = field(default_factory=list)
    cannon_type: str = "Standard Culverins"
    quality: dict = field(default_factory=default_ship_quality)
    disabled: bool = False
    crew: int | None = None
    crew_morale: float = 65.0
    crew_loyalty: float = 65.0
    boarding_loot: list = field(default_factory=list)
    boarding_loot_generated: bool = False
    npc_boarding_target_name: str = ""
    npc_boarding_timer: float = 0.0
    npc_rescue_target_name: str = ""
    attributes: list = field(default_factory=list)
    running_from: str = ""
    search_point: list = field(default_factory=list)
    crippled_grace: float = 0.0
    orders: dict = field(default_factory=dict)
    mission_id: str = ""
    racing: bool = False
    scripted: bool = False
    attitude_settled: bool = False
    hail_memory: dict = field(default_factory=dict)


@dataclass
class Cannonball:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    owner: str
    source_commander: str = ""
    source_faction: str = ""
    source_fleet_id: str = ""
    damage: float = 1.0
    friendly_target: object = None
    spent: bool = False

@dataclass
class TreasureSite:
    treasure_id: str
    island_name: str
    polygon: list
    chest_x: float
    chest_y: float
    bottle_x: float
    bottle_y: float
    map_title: str
    clue: str
    riddle: str
    answers: list
    correct_answer: int
    reward: int
    relic: str
    map_found: bool = False
    revealed: bool = False
    dug: bool = False
    trees: list = field(default_factory=list)


@dataclass
class DayJob:
    job_id: str
    kind: str
    title: str
    source: str
    destination: str
    reward: int
    speaker: str
    offer_text: str
    payload: str
    objective: str
    target_x: float = None
    target_y: float = None
    stage: str = "offered"
    rescued: bool = False
    expires_at: float = 0.0
    target_name: str = ""
    target_event_id: str = ""
    inspection_chance: float = 0.0
    express: bool = False
    deadline_at: float = 0.0
    passengers: int = 0
    tons: float = 0.0
    ship_classes: list = field(default_factory=list)
    raider_class: str = ""
    ships: list = field(default_factory=list)
    arrived: list = field(default_factory=list)


@dataclass
class ShipwreckSite:
    wreck_id: str
    name: str
    x: float
    y: float
    heading: float
    vessel_name: str
    age_description: str
    description: str
    hazard_description: str
    risk_level: int
    surface_gold: int
    deep_gold: int
    rare_discovery: str
    rare_chance: float
    discovered: bool = False
    surface_salvaged: bool = False
    deep_attempted: bool = False
    rare_found: bool = False

    @property
    def fully_salvaged(self):
        return self.surface_salvaged and self.deep_attempted
