from ..common import *
from ..harbour_geometry import harbour_kind_for, harbour_layout, nearest_land, position_port_anchor
from ..settlements import build_port_settlement

MOST_PLACES_FROM_ANCHOR = 7
SEA_ROOM = 90.0


class HarboursMixin:
    """The harbours and towns as built, and who is lying in which berth."""

    def lay_out_harbours(self):
        self.harbour_layouts = {}
        self.port_settlements = {}
        for port in self.ports:
            self.lay_out_harbour(port)
        self.gather_harbour_walls()

    def lay_out_harbour(self, port):
        """Build, or rebuild, one harbour and the town behind it."""
        position_port_anchor(port)
        layout = harbour_layout(port, self.land)
        port.x, port.y = layout.anchor
        self.harbour_layouts[port.name] = layout
        land = nearest_land(port, self.land)
        neighbours = [other for name, other in self.port_settlements.items() if name != port.name and other["island_polygon"] is land]
        self.port_settlements[port.name] = build_port_settlement(port, layout, land, neighbours)

    def open_port(self, port, greeting="", news=""):
        """Put a harbour into the world, with everything a harbour needs."""
        self.ports.append(port)
        self.ports_by_name[port.name] = port
        self.rebuild_harbour(port)
        self.set_port_words(port, greeting, news)
        self.port_defence_cooldowns[port.name] = 0.0
        if port.name not in self.market_state:
            self.open_market(port, len(self.ports) - 1)

    def close_port(self, port):
        """Take a harbour out of the world, along with any business that anybody had there."""
        self.ports = [other for other in self.ports if other is not port]
        self.ports_by_name.pop(port.name, None)
        self.forget_harbour(port.name)
        self.market_state.pop(port.name, None)
        self.port_defence_cooldowns.pop(port.name, None)
        self.forget_day_jobs_about(port.name)
        for ship in self.traffic_ships:
            if ship.destination == port.name or any(stop.get("port") == port.name for stop in ship.route_plan):
                ship.destination = min(self.ports, key=lambda other: math.hypot(other.x - ship.x, other.y - ship.y)).name
                ship.route_plan, ship.route_index = [], 0
        if self.last_docked_port == port.name:
            self.last_docked_port = min(self.ports, key=lambda other: math.hypot(other.x - self.ship_x, other.y - self.ship_y)).name

    def set_port_words(self, port, greeting="", news=""):
        """What the harbour office says, and the talk on the quay."""
        known = PORT_GREETING_TEXT.get(port.name, f"The harbour office at {port.name} smells of tar, salt, and damp ledgers. A clerk looks up as you enter.")
        self.port_greetings[port.name] = greeting or f"{known} The harbour flies the colours of the {port.faction}."
        if port.services.get("harbour_news", False):
            self.news_by_port[port.name] = news or self.news_by_port.get(port.name) or PORT_NEWS_TEXT.get(
                port.name, f"Word from {port.region}: merchant captains report strange sails, missing cargoes, and unfamiliar agents asking after old charts.")

    def rebuild_harbour(self, port):
        if port.name in self.withheld_ports:
            return
        self.lay_out_harbour(port)
        self.gather_harbour_walls()
        if self.docked_port == port.name:
            self.player_berth_slot = self.central_berth(port)
            self.ship_x, self.ship_y, self.ship_heading = self.berth_pose(port, self.player_berth_slot)
            self.last_docked_port_slot = self.player_berth_slot

    def refresh_harbour_kind(self, port):
        """A place that has changed hands, or come up in the world, builds to suit."""
        layout = self.harbour_layouts.get(port.name)
        if layout is None or layout.kind != harbour_kind_for(port):
            self.rebuild_harbour(port)

    def forget_harbour(self, name):
        self.harbour_layouts.pop(name, None)
        self.port_settlements.pop(name, None)
        self.gather_harbour_walls()

    def gather_harbour_walls(self):
        self.harbour_wall_polygons = [polygon for layout in self.harbour_layouts.values() for polygon in layout.collision_polygons]

    def berth_slots(self, port):
        return range(len(self.harbour_layouts[port.name].berths))

    def berth_pose(self, port, slot):
        """(x, y, heading) of a ship made fast in this berth."""
        berths = self.harbour_layouts[port.name].berths
        return berths[int(slot) if 0 <= int(slot) < len(berths) else self.central_berth(port)]

    def harbour_berth_position(self, port, slot):
        return self.berth_pose(port, slot)[:2]

    def central_berth(self, port):
        berths = self.harbour_layouts[port.name].berths
        return min(range(len(berths)), key=lambda slot: math.hypot(berths[slot][0] - port.x, berths[slot][1] - port.y))

    def departure_heading(self, port, slot):
        return self.way_out(port, *self.harbour_berth_position(port, slot))

    def way_out(self, port, x, y):
        """Straight out to sea, or towards the entrance if there is a wall in the way."""
        layout = self.harbour_layouts[port.name]
        reach = layout.end_distance + 60.0
        ahead = (x + layout.axis[0] * reach, y + layout.axis[1] * reach)
        if not any(segment_intersects_polygon_with_radius((x + layout.axis[0] * 30.0, y + layout.axis[1] * 30.0), ahead, wall, 20.0) for wall in layout.collision_polygons):
            return port.exit_heading
        return math.degrees(math.atan2(port.shore_y + layout.axis[1] * reach - y, port.shore_x + layout.axis[0] * reach - x)) % 360.0

    def is_clear_of_harbour(self, port, x, y):
        layout = self.harbour_layouts[port.name]
        return (x - port.shore_x) * layout.axis[0] + (y - port.shore_y) * layout.axis[1] > layout.end_distance + SEA_ROOM

    def occupied_harbour_slots(self, port):
        used = {ship.berth_slot for ship in self.traffic_ships
                if ship.hull > 0 and ship.port_dwell > 0.0 and ship.berth_port == port.name}
        used |= {ship.orders["slot"] for ship in self.fleet if ship.hull > 0 and self.is_moored(ship, port.name)}
        if self.docked_port == port.name:
            used.add(self.player_berth_slot)
        return used.intersection(self.berth_slots(port))

    def nearest_available_harbour_slot(self, port, x, y, occupied=None):
        used = self.occupied_harbour_slots(port) if occupied is None else set(occupied)
        free = [slot for slot in self.berth_slots(port) if slot not in used]
        return min(free, key=lambda slot: math.dist(self.harbour_berth_position(port, slot), (x, y)), default=None)

    def harbour_holding_position(self, port, ship):
        """Where a ship lies while she waits for a berth."""
        layout = self.harbour_layouts[port.name]
        place = sum((index + 1) * ord(character) for index, character in enumerate(ship.name)) % MOST_PLACES_FROM_ANCHOR - MOST_PLACES_FROM_ANCHOR // 2
        out = max(260.0, layout.end_distance - math.dist((port.x, port.y), (port.shore_x, port.shore_y)) + 110.0)
        return (port.x + layout.axis[0] * out + layout.perpendicular[0] * place * 62.0,
                port.y + layout.axis[1] * out + layout.perpendicular[1] * place * 62.0)
