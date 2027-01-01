from ..common import *
from .. import world_data
from ..harbour_geometry import nearest_land
from ..islands import Island

DISCOVERY_DISTANCE = 1100.0
LOOKOUT_SECONDS = 0.5
AUTHORED_PROPERTIES = {"hidden", "discoverable", "description", "region", "terrain", "volcano"}


class IslandsMixin:
    """The register of islands, and finding the ones that are on nobody's chart.

    self.islands, self.land and self.ports hold what is there. An island that can't be discovered is kept out of
    them, along with its harbours, so that nothing else in the game has to ask.
    """

    def register_islands(self, origins):
        """origins gives the kind and name of each piece of land, in the same order as self.land."""
        self.islands = [Island(name, polygon, kind) for polygon, (kind, name) in zip(self.land, origins)]
        self.withheld_islands, self.withheld_ports = [], {}
        self._lookout_elapsed = 0.0
        for site in self.treasure_sites:
            self.islands.append(Island(site.island_name, site.polygon, "treasure isle", hidden=True))
        self.note_harbours_of_islands()
        taken = set()
        for index, island in enumerate(self.islands):
            island.name = island.name or (island.harbours[0] if island.harbours else f"Uncharted Cay {index + 1}")
            if island.name in taken:
                island.name = f"{island.name} ({index + 1})"
            taken.add(island.name)
            island.region = self.region_around(*island.centre)
            for key, value in world_data.ISLAND_PROPERTIES.get(island.name, {}).items():
                if key in AUTHORED_PROPERTIES:
                    setattr(island, key, value)
            if STARTING_PORT_NAME in island.harbours:
                island.discoverable = island.found = True
            site = self.treasure_site_on(island)
            if site is not None:
                site.revealed = island.charted

    def every_island(self):
        return [*self.islands, *self.withheld_islands]

    def every_port(self):
        return [*self.ports, *self.withheld_ports.values()]

    def note_harbours_of_islands(self):
        islands = {id(island.polygon): island for island in self.every_island() if island.kind != "treasure isle"}
        coasts = [island.polygon for island in islands.values()]
        for island in self.every_island():
            island.harbours = []
        for port in self.every_port() if coasts else ():
            islands[id(nearest_land(port, coasts))].harbours.append(port.name)

    def known_ports(self):
        """The harbours that people talk about, and that charts show: all of them, apart from those on an island that nobody has found."""
        secret = {name for island in self.islands if not island.charted for name in island.harbours}
        return [port for port in self.ports if port.name not in secret]

    def port_on_chart(self, name):
        """The harbour of that name, if the captain would know where to look for it."""
        port = self.ports_by_name.get(str(name))
        return port if port in self.known_ports() else None

    def known_factions(self):
        """Everybody the captain may have heard of, which leaves out those who only live where nobody has been."""
        known = {port.faction for port in self.known_ports()}
        unheard_of = {port.faction for port in self.every_port()} - known
        return [faction for faction in FACTION_NAMES if faction not in unheard_of]

    def region_around(self, x, y):
        nearest = min(self.ports, key=lambda port: math.hypot(port.x - x, port.y - y), default=None)
        return nearest.region if nearest else DEFAULT_WORLD_REGION

    def treasure_site_on(self, island):
        return next((site for site in self.treasure_sites if site.polygon is island.polygon), None)

    def find_island(self, name, among):
        wanted = str(name).casefold()
        site = next((site for site in self.treasure_sites if site.treasure_id == str(name)), None)
        return next((island for island in among if island.name.casefold() == wanted or (site and island.polygon is site.polygon)), None)

    def island_named(self, name):
        return self.find_island(name, self.islands)

    def any_island_named(self, name):
        """Like island_named, but it knows the islands that can't be discovered too. For scripts."""
        return self.find_island(name, self.every_island())

    def is_withheld(self, polygon):
        return any(island.polygon is polygon for island in self.withheld_islands)

    def island_is_there(self, island):
        """A treasure isle is only found by somebody who has worked out where to look."""
        site = self.treasure_site_on(island)
        return site is None or site.revealed

    def nearest_island(self, x, y, reach=math.inf):
        """(island, point on its shore, distance), or None if there is no land within reach."""
        found = []
        for island in self.islands:
            left, top, right, bottom = island.bounds
            if (reach == math.inf or left - reach <= x <= right + reach and top - reach <= y <= bottom + reach) and self.island_is_there(island):
                point, distance = island.nearest_shore(x, y)
                found.append((distance, len(found), island, point))
        distance, _, island, point = min(found, default=(math.inf, 0, None, None))
        return (island, point, distance) if island is not None and distance <= reach else None

    def add_scripted_island(self, name, polygon, **properties):
        island = Island(name, polygon, "scripted", region=self.region_around(*polygon[0]), **properties)
        self.place_island(island)
        return island

    def remove_island(self, island):
        self.withheld_islands = [other for other in self.withheld_islands if other is not island]
        self.islands = [other for other in self.islands if other is not island]
        self.land = [polygon for polygon in self.land if polygon is not island.polygon]

    def reshape_island(self, island, polygon):
        self.land = [polygon if other is island.polygon else other for other in self.land]
        island.polygon = polygon
        island.measure()
        self.settle_harbours()

    def scripted_islands(self):
        return [island for island in self.every_island() if island.kind == "scripted"]

    def set_discoverable(self, island, discoverable):
        """False if it can't be done, because the captain is lying in one of its harbours, or there are no others."""
        if discoverable == island.discoverable:
            return True
        if not discoverable and (self.docked_port in island.harbours or len(island.harbours) >= len(self.ports)):
            return False
        island.discoverable = discoverable
        self.place_island(island)
        return True

    def place_island(self, island):
        """Put an island into the world, or keep it out, according to whether it can be discovered."""
        self.remove_island(island)
        site = self.treasure_site_on(island)
        if island.discoverable:
            self.islands.append(island)
            if site is None:
                self.land.append(island.polygon)
        else:
            self.withheld_islands.append(island)
        if site is not None:
            site.revealed = island.charted
        self.settle_harbours()
        if island.discoverable:
            self.float_ships_off(island)

    def settle_harbours(self):
        """Work out which island each harbour stands on. A harbour is only there if its island is."""
        self.note_harbours_of_islands()
        withheld = {name for island in self.withheld_islands for name in island.harbours}
        for port in [port for port in self.ports if port.name in withheld]:
            self.close_port(port)
            self.withheld_ports[port.name] = port
        for name in [name for name in self.withheld_ports if name not in withheld]:
            self.open_port(self.withheld_ports.pop(name))

    def withhold_undiscoverable_islands(self):
        for island in [island for island in self.islands if not island.discoverable]:
            self.place_island(island)

    def change_island_knowledge(self, island, hidden=None, discoverable=None, announce=True):
        """Say whether an island is hidden, and whether it can be discovered. None leaves that as it is."""
        was_charted = island.charted and self.island_is_there(island)
        if hidden is not None and hidden != island.hidden:
            island.hidden, island.found = hidden, False
        if discoverable is not None and not self.set_discoverable(island, discoverable):
            return False
        if island.charted and not was_charted:
            self.mark_on_chart(island, announce)
        return True

    def mark_on_chart(self, island, announce=True):
        site = self.treasure_site_on(island)
        if site is not None:
            site.revealed = True
        self.set_world_flag(f"island_discovered:{island.name}", True)
        if announce:
            self.add_journal(f"The island of {island.name} has been marked on your chart.")
            self.toast_message(f"{island.name} is on your chart.", 4.0)

    def float_ships_off(self, island):
        """Land has come up where there was water. Nobody is left standing on it."""
        for ship in (*self.traffic_ships, *self.pirates, *self.fleet):
            if island.contains(ship.x, ship.y):
                ship.x, ship.y = self.find_safe_water_position(ship.x, ship.y, max_radius=island.width + island.height) or (ship.x, ship.y)
        if not self.docked_port and island.contains(self.ship_x, self.ship_y):
            self.ship_x, self.ship_y = self.find_safe_water_position(self.ship_x, self.ship_y, max_radius=island.width + island.height) or (self.ship_x, self.ship_y)
            self.ship_vx = self.ship_vy = 0.0

    def keep_lookout(self, dt):
        """Notice any island that has come in sight."""
        self._lookout_elapsed += dt
        if self._lookout_elapsed < LOOKOUT_SECONDS:
            return
        self._lookout_elapsed = 0.0
        for island in self.islands:
            if not island.found and island.is_within(self.ship_x, self.ship_y, DISCOVERY_DISTANCE) and self.island_is_there(island):
                self.discover_island(island)

    def discover_island(self, island, announce=True):
        if island.found or not island.discoverable:
            return False
        was_hidden = island.hidden
        island.found, island.hidden = True, False
        self.set_world_flag(f"island_discovered:{island.name}", True)
        if was_hidden and announce:
            self.add_journal(f"Found an island that is on no chart: {island.name}. It has been marked.")
            self.toast_message(f"Land, where the chart has none: {island.name}.", 6.0)
        self.dispatch_mission_trigger("island_discovered", {
            "name": island.name, "island": island.name, "was_hidden": was_hidden, "kind": island.kind,
            "x": island.centre[0], "y": island.centre[1],
        })
        return True

    def reveal_island(self, name):
        """Put an island on the chart without anybody having to sail there. True if there is one of that name.

        One that can't be discovered yet goes on the chart as soon as it can be.
        """
        island = self.any_island_named(name)
        if island is None:
            return False
        if island.charted:
            self.set_world_flag(f"island_discovered:{island.name}", True)
        return self.change_island_knowledge(island, hidden=False)

    def hide_island(self, name):
        island = self.any_island_named(name)
        if island is not None:
            self.change_island_knowledge(island, hidden=True)
            self.world_flags.pop(f"island_discovered:{island.name}", None)
        return island is not None

    def island_state_for_save(self):
        return {island.name: {"hidden": island.hidden, "found": island.found, "discoverable": island.discoverable} for island in self.every_island()}

    def restore_island_state(self, saved):
        for island in self.every_island():
            record = saved.get(island.name, {})
            island.hidden = bool(record.get("hidden", island.hidden))
            island.found = bool(record.get("found", record.get("discovered", island.found or self.world_flags.get(f"island_discovered:{island.name}", False))))
            self.set_discoverable(island, bool(record.get("discoverable", island.discoverable)))
