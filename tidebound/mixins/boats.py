from ..common import *
from .. import world_data
from ..voyage_calendar import SIMULATION_SECONDS_PER_GAME_DAY
from .hud import UNITS_PER_LEAGUE

HAILING_DISTANCE = 210.0
TOO_FAST_TO_LOWER = 70.0
BEACHING_DISTANCE = 62.0
LOWERING_DISTANCE = 260.0
LANDING_STRETCH = 2400.0
WALK_INTO_TOWN = 1100.0
WARPING_DISTANCE = 2600.0
CLOSE_UP = 1.9
BOW_ON_SAND = 10.0
BEACH_REFRESH_DAYS = 12


class BoatsMixin:
    """The ship's boat: lowering it, coming home in it, taking to it when she sinks, and landing on beaches."""

    def in_boat(self):
        return is_ships_boat(self.current_ship)

    def boat_on_deck(self):
        """The class of the boat the flagship is carrying, or an empty string."""
        boat = self.ship_customisation.get("ships_boat", NO_BOAT)
        return "" if boat == NO_BOAT else boat

    def boat_name(self, boat=None):
        return (boat or self.current_ship).lower()

    def ship_left_at_anchor(self):
        return next((ship for ship in self.fleet if ship.left_at_anchor and ship.hull > 0 and not ship.sinking), None)

    def is_out_of_reach_at_anchor(self, ship):
        return ship.left_at_anchor and math.hypot(ship.x - self.ship_x, ship.y - self.ship_y) > WARPING_DISTANCE

    def ship_within_hail(self):
        """The nearest ship of the player's own that a boat could come alongside."""
        near = [
            (math.hypot(ship.x - self.ship_x, ship.y - self.ship_y), index, ship) for index, ship in self.personal_fleet_entries()
            if ship.hull > 0 and not ship.sinking and not ship.parked_port
        ]
        distance, _, ship = min(near, default=(math.inf, 0, None))
        return ship if distance <= HAILING_DISTANCE else None

    def use_boat(self):
        """One key for both: over the side, and back again."""
        if self.docked_port:
            self.open_shipyard()
        elif self.in_boat():
            self.come_aboard()
        else:
            self.lower_boat()

    def lower_boat(self):
        boat = self.boat_on_deck()
        if not boat:
            self.toast_message("There's no boat aboard. Any outfitter will sell you one.", 3.6)
            return False
        if math.hypot(self.ship_vx, self.ship_vy) > TOO_FAST_TO_LOWER:
            self.toast_message(f"She's going too fast to lower the {self.boat_name(boat)}. Take in some sail.", 3.4)
            return False
        ship = self.flagship_as_escort()
        ship.left_at_anchor = True
        ship.vx = ship.vy = 0.0
        self.hold_left_aboard = {"ship": ship.name, "cargo": self.cargo_hold, "costs": self.cargo_average_cost, "salvage": self.salvage_hold}
        self.cargo_hold, self.cargo_average_cost, self.salvage_hold = {}, {}, []
        self.man_boat(boat, ship, SHIP_CLASSES[boat]["maximum_rowers"])
        self.fleet.append(ship)
        self.toast_message(f"The {self.boat_name()} is away. {ship.name} will wait for you here.", 4.6)
        self.dispatch_mission_trigger("boat_lowered", {"name": boat, "boat": boat, "ship": ship.name})
        return True

    def man_boat(self, boat, ship, hands):
        """Put the captain and some of the hands into the boat, and leave the ship to the rest."""
        self.cancel_port_autopilot(show_message=False)
        party = max(1, min(hands, ship.crew - 1 if ship.crew > 1 else 1))
        ship.crew = max(0, ship.crew - party)
        ship.customisation["ships_boat"] = NO_BOAT
        stats = SHIP_CLASSES[boat]
        side = math.radians(ship.heading + 90.0)
        gap = SHIP_COLLISION_RADII[ship.ship_type] + SHIP_COLLISION_RADII[boat] + 6.0
        berth = next((
            (ship.x + math.cos(side) * gap * way, ship.y + math.sin(side) * gap * way) for way in (1, -1)
            if not self.is_ashore(ship.x + math.cos(side) * gap * way, ship.y + math.sin(side) * gap * way)
        ), (ship.x, ship.y))
        self.take_command_of(FleetShip(
            f"The {boat}", boat, *berth, ship.heading, stats["hull"], stats["hull"], crew=max(ship_crew_limits(boat)[0], party),
            crew_morale=ship.crew_morale, crew_loyalty=ship.crew_loyalty,
        ))
        self.ship_x, self.ship_y = berth
        self.ship_vx = self.ship_vy = 0.0
        self.ship_heading = ship.heading
        self.sail_setting = 0.0
        self.camera_zoom_aboard = self.camera_zoom
        self.camera_zoom = max(self.camera_zoom, CLOSE_UP)
        self.camera_follow = True
        self.invalidate_navigation_route(self)
        self.audio.play("boat_away", 0.6)

    def is_ashore(self, x, y):
        return any(point_in_polygon((x, y), polygon) for polygon, *_ in self.collision_land_candidates(x, y, 60.0))

    def come_aboard(self):
        ship = self.ship_within_hail()
        if ship is None:
            home = self.ship_left_at_anchor()
            if home is None:
                self.toast_message("There's no ship of yours to go back to. Make for a harbour.", 3.6)
            else:
                leagues = math.hypot(home.x - self.ship_x, home.y - self.ship_y) / UNITS_PER_LEAGUE
                self.toast_message(f"{home.name} is {leagues:.1f} leagues off. Row nearer.", 3.4)
            return False
        if not self.hold_will_fit(ship):
            return False
        self.board_from_boat(ship)
        self.ship_x, self.ship_y, self.ship_heading = ship.x, ship.y, ship.heading
        self.ship_vx = self.ship_vy = 0.0
        self.sail_setting = 0.0
        self.camera_zoom = getattr(self, "camera_zoom_aboard", self.camera_zoom)
        self.camera_follow = True
        self.invalidate_navigation_route(self)
        self.audio.play("boat_away", 0.5)
        return True

    def hold_will_fit(self, ship):
        """Whether this ship can take what is in the boat and, if the cargo was left on another, that too."""
        aboard = self.cargo_load()
        left = self.hold_left_aboard
        if left:
            goods, salvage = self.cargo_hold, self.salvage_hold
            self.cargo_hold, self.salvage_hold = left["cargo"], left["salvage"]
            aboard += self.cargo_load()
            self.cargo_hold, self.salvage_hold = goods, salvage
        room = CARGO_CAPACITY_BY_SHIP[ship.ship_type] * ship_customisation_effects(ship.customisation)["cargo"] + ship.upgrades.get("cargo", 0) * 12.0
        if left and left["ship"] != ship.name and aboard > room + 0.001:
            self.toast_message(f"Your cargo is aboard {left['ship']}, and it won't fit in {ship.name}.", 4.2)
            return False
        return True

    def board_from_boat(self, ship):
        """Climb up the side, hoist the boat in, and take the quarterdeck."""
        boat, party = self.current_ship, self.player_crew
        new_command = not ship.left_at_anchor
        own_goods, own_costs, own_salvage = self.cargo_hold, self.cargo_average_cost, self.salvage_hold
        self.fleet = [other for other in self.fleet if other is not ship]
        for other in self.fleet:
            other.left_at_anchor = False
        ship.crew = min(ship_crew_limits(ship.ship_type)[1], ship.crew + party)
        self.take_command_of(ship)
        left, self.hold_left_aboard = self.hold_left_aboard, None
        if left:
            self.cargo_hold, self.cargo_average_cost, self.salvage_hold = left["cargo"], left["costs"], left["salvage"]
            for good, quantity in own_goods.items():
                self.cargo_hold[good] = self.cargo_hold.get(good, 0) + quantity
                self.cargo_average_cost.setdefault(good, own_costs.get(good, 0.0))
            self.salvage_hold.extend(own_salvage)
        stowed = self.stow_boat(boat)
        if new_command:
            self.add_journal(f"Went aboard {ship.name} by boat and took command of her.")
            self.toast_message(f"{ship.name} is your flagship now.{'' if stowed else ' There was no room on her deck for the boat.'}", 4.6)
        else:
            self.toast_message(f"The {self.boat_name(boat)} is hoisted in.", 3.0)
        self.dispatch_mission_trigger("boat_recovered", {"name": boat, "boat": boat, "ship": ship.name})

    def stow_boat(self, boat):
        """Put a boat on the flagship's deck if there's a place for it."""
        if self.boat_on_deck() or not can_carry_boat(self.current_ship, boat):
            return False
        fitted = {**self.ship_customisation, "ships_boat": boat}
        if ship_outfit_usage(self.current_ship, self.upgrades, fitted, self.cannon_loadout) > ship_outfit_capacity(self.current_ship) + 0.0001:
            return False
        self.ship_customisation = fitted
        return True

    def board_from_harbour(self, ship):
        """Take command of a ship lying in the same harbour as the boat."""
        if not self.hold_will_fit(ship):
            return False
        self.board_from_boat(ship)
        return True

    def take_to_the_boat(self):
        """The ship is going down. Save the captain, the gold, and whoever fits. True if there was a boat to do it in."""
        if not self.boat_on_deck():
            return False
        wreck = self.abandon_ship()
        wreck.hull = 1
        self.start_ship_sinking(wreck, "the sea")
        self.add_journal(f"{wreck.name} is lost. The captain, {self.player_crew} hands and the ship's gold got away in the {self.boat_name()}. Everything else went down with her.")
        self.tell_the_castaways(wreck, f"{wreck.name} is going. Somebody has already cut the {self.boat_name()} loose, and somebody else puts the gold in your arms and you over the side after it.")
        return True

    def slip_away_from_boarders(self, captor):
        """The ship has been taken. The captain goes out over the far side, if there is a boat there."""
        if not self.boat_on_deck():
            return False
        prize = self.abandon_ship()
        self._npc_capture_disabled_vessel(captor, prize)
        self.add_journal(f"{captor.name} took {prize.name}. The captain and the ship's gold got away over the far side in the {self.boat_name()}. Everything else went with the ship.")
        self.tell_the_castaways(prize, f"{captor.name} has {prize.name}. While they're arguing about who gets the cabin, you go out of its window with the gold, and the {self.boat_name()} is underneath.")
        return True

    def tell_the_castaways(self, lost_ship, words):
        """Everything stops for a moment, so that nobody misses finding themselves in a boat."""
        hands = "Nobody else is" if self.player_crew <= 1 else f"{self.player_crew} of the hands are"
        advice = self.advice_to_castaways(lost_ship)
        if self.conversation is None:
            self.start_custom_conversation("Into the Boat", [TextNode(words), TextNode(f"{hands} in the boat with you. Nobody will waste a shot on a boat. {advice}")])
        self.toast_message(f"You and the gold are in the {self.boat_name()}. {advice}", 9.0)

    def abandon_ship(self):
        """Put everybody who fits into the boat for good, and leave the ship with everything in her."""
        boat = self.boat_on_deck()
        ship = self.flagship_as_escort()
        self.man_boat(boat, ship, ship_crew_limits(boat)[1])
        self.fleet.append(ship)
        self.cargo_hold, self.cargo_average_cost, self.salvage_hold = {}, {}, []
        self.lose_cargo_contracts(ship.name)
        self.projectiles = [ball for ball in self.projectiles if ball.owner in PLAYER_SIDE_GUNS]
        return ship

    def advice_to_castaways(self, lost_ship):
        rescuers = any(not ship.parked_port and ship is not lost_ship for _, ship in self.personal_fleet_entries())
        return "Bring the boat alongside one of your ships and press B." if rescuers else "Make for a harbour."

    def lose_cargo_contracts(self, ship_name):
        lost = [job for job in self.active_day_jobs if job.stage == "deliver" and job.kind not in {"passenger", "convoy"}]
        if lost:
            self.active_day_jobs = [job for job in self.active_day_jobs if job not in lost]
            self.add_journal(f"The goods promised to {', '.join(sorted({job.destination for job in lost}))} were lost with {ship_name}.")

    def note_loss_of_anchored_ship(self):
        """If the ship was sunk or taken while the captain was away in the boat, her cargo is gone with her."""
        if self.hold_left_aboard and self.in_boat() and self.ship_left_at_anchor() is None:
            name = self.hold_left_aboard["ship"]
            self.hold_left_aboard = None
            self.lose_cargo_contracts(name)
            self.add_journal(f"{name} was lost while the captain was away in the boat.")
            self.toast_message(f"{name} is gone, and everything aboard her. You have the boat and your gold.", 7.0)

    def shore_within_reach(self):
        """(island, x, y) of a beach the boat can be run up on, or None. Any shore will do, as long as it is land and not a quay."""
        if self.docked_port or not self.in_boat():
            return None
        found = self.nearest_island(self.ship_x, self.ship_y, BEACHING_DISTANCE)
        if found is None:
            return None
        island, (x, y), _ = found
        if any(point_in_polygon((x, y), wall) for wall in self.harbour_wall_polygons):
            return None
        return island, x, y

    @staticmethod
    def landing_key(island, x, y):
        """Small islands have one beach. On a long coast every few miles of shore is a different place."""
        place = f"{island.centre[0]:.0f}:{island.centre[1]:.0f}"
        if max(island.width, island.height) < LANDING_STRETCH * 1.5:
            return place
        return f"{place}:{x // LANDING_STRETCH:.0f}:{y // LANDING_STRETCH:.0f}"

    def lying_off_a_beach(self):
        """Whether the ship is near enough to an open shore to make lowering a boat worth while."""
        if self.near_port or math.hypot(self.ship_vx, self.ship_vy) > TOO_FAST_TO_LOWER:
            return False
        return self.nearest_island(self.ship_x, self.ship_y, LOWERING_DISTANCE) is not None

    def land_here(self):
        """Run the boat up the beach and see what is there."""
        shore = self.shore_within_reach()
        if shore is None:
            return False
        island, x, y = shore
        inshore = math.atan2(y - self.ship_y, x - self.ship_x)
        self.ship_heading = math.degrees(inshore) % 360.0
        self.ship_x, self.ship_y = x - math.cos(inshore) * BOW_ON_SAND, y - math.sin(inshore) * BOW_ON_SAND
        self.ship_vx = self.ship_vy = self.sail_setting = 0.0
        self.oars_deployed = False
        self.hear_grounding(0.3)
        self.discover_island(island)
        key = self.landing_key(island, x, y)
        today = self.world_time / SIMULATION_SECONDS_PER_GAME_DAY
        last = self.landfalls.get(key)
        self.landfalls[key] = today
        self.set_world_flag(f"landed_on:{island.name}", True)
        self.dispatch_mission_trigger("ashore", {"name": island.name, "island": island.name, "boat": self.current_ship, "first": last is None, "x": x, "y": y})
        if self.conversation is None:
            self.start_custom_conversation("Ashore", self.scene_ashore(island, x, y, today, last))
        return True

    def scene_ashore(self, island, x, y, today, last):
        scenes = world_data.LANDFALLS
        town = min((port for port in self.ports if math.hypot(port.shore_x - x, port.shore_y - y) < WALK_INTO_TOWN),
                   key=lambda port: math.hypot(port.shore_x - x, port.shore_y - y), default=None)
        if town is not None:
            return self.scene_near_town(town, last, today)
        if last is None and scenes:
            unseen = [index for index in range(len(scenes)) if index not in self.landfalls_seen] or list(range(len(scenes)))
            index = self.rng.choice(unseen)
            self.landfalls_seen = [*(seen for seen in self.landfalls_seen if seen != index), index]
            return self.landfall_nodes(scenes[index])
        if last is None or today - last >= BEACH_REFRESH_DAYS:
            self.adjust_crew_state(4.0, 1.0, reason="An afternoon ashore, with fresh water.")
            return [TextNode("You fill the casks at the stream. Somebody's found some limes. It's a good place, and you've been here before, so you know where to sit."
                             if last is not None else f"You run the boat up the sand of {island.name}. There's a stream, and shade, and nobody at all.")]
        return [TextNode("There are your own footprints, going up the beach and coming back. There's nothing here that you didn't look at last time.")]

    def scene_near_town(self, town, last, today):
        """A beach with a harbour round the corner has people on it, and people talk."""
        news = self.news_by_port.get(town.name)
        nodes = [TextNode(f"You run the boat up the sand, a short walk from {town.name}. Some children come to see whether you're pirates. They're disappointed.")]
        if last is None or today - last >= BEACH_REFRESH_DAYS:
            self.adjust_crew_state(2.0, 0.5, reason=f"A few hours ashore near {town.name}.")
        if news:
            nodes.append(TextNode(f"A man mending a net gives you the news from the quay without being asked. {news}"))
        return nodes

    @staticmethod
    def landfall_nodes(scene):
        nodes = [TextNode(line) for line in scene["text"]]
        options = [
            OptionNode(option["text"], [*(TextNode(line) for line in option.get("reply", ())), *(CommandNode(*command.split(None, 1)) for command in option.get("do", ()))])
            for option in scene.get("options", ())
        ]
        if options:
            nodes.append(ChoiceNode(options))
        return [*nodes, *(CommandNode(*command.split(None, 1)) for command in scene.get("do", ()))]

    def look_after_the_shipwrecked(self):
        """Nobody is left on a quay for want of the price of a hull."""
        if not self.in_boat() or any(ship.hull > 0 for _, ship in self.personal_fleet_entries()) or self.gold >= CHEAPEST_START:
            return
        launch = FleetShip(generate_ship_name(self.rng, self.used_ship_names), WRECKED_CAPTAINS_SHIP, self.ship_x, self.ship_y, self.ship_heading, 1, 1)
        launch.max_hull = SHIP_CLASSES[WRECKED_CAPTAINS_SHIP]["hull"]
        launch.hull = round(launch.max_hull * 0.7)
        self.fleet.append(launch)
        self.board_from_harbour(launch)
        self.add_journal(f"Came into {self.docked_port} in an open boat with nothing. The harbourmaster gave me {launch.name}, a launch that nobody had claimed.")
        self.start_custom_conversation("The Harbourmaster", [
            TextNode("The harbourmaster watches you come up the steps. He looks at the boat. He looks at your boots, which squelch."),
            TextNode(f"\"There's a launch on the mud behind the chandler's,\" he says. \"The *{launch.name.removeprefix('The ')}*. Nobody's paid her dues since her owner went off to be a priest.\" He writes something in his book, and blots it, and doesn't show you. \"Nobody has to be anywhere for ever, captain. Bring her back when you've got a better one. Or don't.\""),
        ])


PLAYER_SIDE_GUNS = frozenset({"player", "fleet", "mission_support"})
WRECKED_CAPTAINS_SHIP = "Launch"
CHEAPEST_START = 260
