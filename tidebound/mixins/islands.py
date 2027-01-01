from ..common import *
from .. import world_data
from ..harbour_geometry import nearest_land
from ..islands import Island

DISCOVERY_DISTANCE = 1100.0
LOOKOUT_SECONDS = 0.5


class IslandsMixin:
    """The register of islands, and finding the ones that are on nobody's chart."""

    def register_islands(self, origins):
        """origins gives the kind and name of each piece of land, in the same order as self.land."""
        self.islands = [Island(name, polygon, kind) for polygon, (kind, name) in zip(self.land, origins)]
        self._lookout_elapsed = 0.0
        for site in self.treasure_sites:
            self.islands.append(Island(site.island_name, site.polygon, "treasure isle", hidden=True))
        by_polygon = {id(island.polygon): island for island in self.islands}
        for port in self.ports:
            by_polygon[id(nearest_land(port, self.land))].harbours.append(port.name)
        taken = set()
        for index, island in enumerate(self.islands):
            island.name = island.name or (island.harbours[0] if island.harbours else f"Uncharted Cay {index + 1}")
            if island.name in taken:
                island.name = f"{island.name} ({index + 1})"
            taken.add(island.name)
            island.region = self.region_around(*island.centre)
            for key, value in world_data.ISLAND_PROPERTIES.get(island.name, {}).items():
                setattr(island, key, value)
            if STARTING_PORT_NAME in island.harbours:
                island.discovered = True

    def region_around(self, x, y):
        nearest = min(self.ports, key=lambda port: math.hypot(port.x - x, port.y - y), default=None)
        return nearest.region if nearest else DEFAULT_WORLD_REGION

    def island_named(self, name):
        wanted = str(name).casefold()
        site = next((site for site in self.treasure_sites if site.treasure_id == str(name)), None)
        return next((island for island in self.islands if island.name.casefold() == wanted or (site and island.polygon is site.polygon)), None)

    def island_is_there(self, island):
        """A treasure isle is only found by somebody who has worked out where to look."""
        site = next((site for site in self.treasure_sites if site.polygon is island.polygon), None)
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
        self.islands.append(island)
        self.land.append(polygon)
        return island

    def remove_island(self, island):
        self.islands = [other for other in self.islands if other is not island]
        self.land = [polygon for polygon in self.land if polygon is not island.polygon]

    def reshape_island(self, island, polygon):
        self.land = [polygon if other is island.polygon else other for other in self.land]
        island.polygon = polygon
        island.measure()

    def scripted_islands(self):
        return [island for island in self.islands if island.kind == "scripted"]

    def keep_lookout(self, dt):
        """Notice any island that has come in sight."""
        self._lookout_elapsed += dt
        if self._lookout_elapsed < LOOKOUT_SECONDS:
            return
        self._lookout_elapsed = 0.0
        for island in self.islands:
            if not island.discovered and island.is_within(self.ship_x, self.ship_y, DISCOVERY_DISTANCE) and self.island_is_there(island):
                self.discover_island(island)

    def discover_island(self, island, announce=True):
        if island.discovered:
            return False
        was_hidden = island.hidden
        island.discovered, island.hidden = True, False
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
        """Put an island on the chart without anybody having to sail there. True if there is one of that name."""
        island = self.island_named(name)
        if island is None:
            return False
        for site in self.treasure_sites:
            if site.polygon is island.polygon:
                site.revealed = True
        if not island.charted:
            self.add_journal(f"The island of {island.name} has been marked on your chart.")
            self.toast_message(f"{island.name} is on your chart.", 4.0)
        island.hidden = False
        self.set_world_flag(f"island_discovered:{island.name}", True)
        return True

    def island_state_for_save(self):
        return {island.name: {"hidden": island.hidden, "discovered": island.discovered} for island in self.islands}

    def restore_island_state(self, saved):
        for island in self.islands:
            record = saved.get(island.name, {})
            island.hidden = bool(record.get("hidden", island.hidden))
            island.discovered = bool(record.get("discovered", island.discovered or self.world_flags.get(f"island_discovered:{island.name}", False)))
