from ..common import *
from ..sailing import (
    Conditions, Course, Helm, canvas_push, handling, make_way, oar_push, rig_of, speed_to_turn_within, trim, turning_rate, water_drag, wind_in_sails,
)

RIG_CHECKED_EVERY = 1.0
LOOKOUT_EVERY = 0.4
LOOKS_AHEAD_SECONDS = 2.6
SLOWEST_IN_DANGER = 24.0
SLACK_WIND = 0.32
LIGHT_AIRS = 0.22
CLOSING_SECONDS = 4.0
ON_STATION = 30.0
COMING_TO_THE_MARK = 1000.0
SLOWEST_TURN = 10.0
HAULS_OFF_FOR = 40.0
WARPING_SPEED = 45.0
CLOSE_COMPANY = 320.0
WAKE = 230.0
BARELY_MOVING = 12.0
STILL = 0.0


def flagship_attribute(name):
    return property(lambda game: getattr(game, name), lambda game, value: setattr(game, name, value))


class SailingMixin:
    """Every ship goes through sail_ship. The player has her by the wheel; the others have captains, who can only ask for
    the same rudder, canvas and oars."""

    x, y = flagship_attribute("ship_x"), flagship_attribute("ship_y")
    vx, vy = flagship_attribute("ship_vx"), flagship_attribute("ship_vy")
    heading = flagship_attribute("ship_heading")

    def conditions(self):
        return Conditions(self.wind_angle, max(0.0, self.wind_strength) * self.weather_sailing_factor(), self.weather_turn_factor(),
                          self.WEATHER_PROFILES[self.weather_name]["sea"], self.world_time)

    def rig(self, ship):
        if ship is self:
            return rig_of(self.player_ship_stats(), self.upgrades, self.in_boat())
        checked, rig = getattr(ship, "_rig", (-math.inf, None))
        if rig is None or abs(self.world_time - checked) >= RIG_CHECKED_EVERY:
            abilities = handling(SHIP_CLASSES[ship.ship_type], ship_customisation_effects(getattr(ship, "customisation", None)),
                                 self.vessel_crew_efficiency(ship, "movement"), ship.crew_morale, ship.crew_loyalty, ship_rower_count(ship.ship_type, ship.crew))
            rig = rig_of(abilities, getattr(ship, "upgrades", None) or {}, is_ships_boat(ship.ship_type))
            ship._rig = (self.world_time, rig)
        return rig

    def sail_ship(self, ship, helm, dt):
        """Move a ship one step. Returns the way she was pushed off the shore, or None if she has water under her."""
        rig = self.rig(ship)
        ship_type = self.current_ship if ship is self else ship.ship_type
        ship.sail_setting = trim(ship.sail_setting, helm.sail, dt)
        ship.oars_deployed = helm.rowing if rig.canvas > 0.0 else ship.sail_setting > 0.02
        helm = helm._replace(rudder=self.rudder_answered(ship, helm.rudder, dt), sail=ship.sail_setting, rowing=ship.oars_deployed)
        ship.heading, ship.vx, ship.vy = make_way(ship.heading, ship.vx, ship.vy, rig, helm, self.conditions(), dt)
        x, y = ship.x + ship.vx * dt, ship.y + ship.vy * dt
        radius = SHIP_COLLISION_RADII.get(ship_type, PLAYER_RADIUS)
        ship.x, ship.y, ship.vx, ship.vy, aground = self.resolve_ship_land_collision(x, y, ship.vx, ship.vy, radius)
        self.apply_reef_damage(ship, dt, kind="player" if ship is self else "npc", ship_radius=radius)
        return (ship.x - x, ship.y - y) if aground else None

    def rudder_answered(self, ship, rudder, dt):
        """A ship without enough hands wanders off her course."""
        instability = self.vessel_crew_instability(ship)
        if instability <= 0.0:
            return rudder
        rudder = clamp(rudder + self.vessel_crew_steering_error(ship) / 90.0, -1.0, 1.0)
        return rudder * -0.35 if self.rng.random() < instability * max(0.0, dt) * 0.18 else rudder

    def steer(self, ship, heading, dt, press=1.0, speed=math.inf):
        """Have her captain hold this heading under up to `press` of her canvas, and keep her down to `speed`."""
        rig, conditions = self.rig(ship), self.conditions()
        way = math.hypot(ship.vx, ship.vy)
        open_water = self.open_water_for(ship)
        if open_water is not None:
            heading, press = math.degrees(math.atan2(open_water[1] - ship.y, open_water[0] - ship.x)), 1.0
            speed = WARPING_SPEED if abs(angle_difference(heading, ship.heading)) < 60.0 else STILL
        speed = min(speed, self.safe_speed(ship, way, dt))
        rudder = clamp(angle_difference(heading, ship.heading) / max(0.001, turning_rate(rig, conditions, way) * dt), -1.0, 1.0)
        needed = math.inf if math.isinf(speed) else max(0.0, speed * water_drag(conditions) + (speed - way) * 0.5)
        if rig.canvas <= 0.0:
            helm = Helm(rudder, min(press, needed / max(0.1, oar_push(rig, conditions))), True)
        else:
            canvas = canvas_push(rig, conditions, ship.heading)
            hard_going = rig.canvas < 0.6 or conditions.wind < LIGHT_AIRS or wind_in_sails(ship.heading, conditions) < SLACK_WIND
            rowing = hard_going and rig.oars > 0.0 and needed > canvas * press * (0.6 if ship.oars_deployed else 1.0)
            helm = Helm(rudder, min(press, needed / canvas) if canvas > 0.0 else press, rowing)
        shove = self.sail_ship(ship, helm._replace(backing=clamp((way - speed - 6.0) / 30.0, 0.0, 1.0)), dt)
        if shove is not None:
            self.head_for_open_water(ship)

    def head_for_open_water(self, ship):
        """After touching ground, or losing the way altogether, a captain sees to getting clear before anything else."""
        if self.open_water_for(ship) is None:
            radius = SHIP_COLLISION_RADII.get(ship.ship_type, PLAYER_RADIUS)
            ship._open_water = (self.find_safe_water_position(ship.x, ship.y, clearance=radius + 30.0), self.world_time)

    def open_water_for(self, ship):
        """Where she is hauling off to, or None once she is clear."""
        place, since = getattr(ship, "_open_water", (None, 0.0))
        if place is None:
            return None
        if math.hypot(place[0] - ship.x, place[1] - ship.y) < ON_STATION or not 0.0 <= self.world_time - since < HAULS_OFF_FOR:
            ship._open_water = (None, 0.0)
            ship._navigation_course_heading = None
            self.invalidate_navigation_route(ship)
            return None
        return place

    def safe_speed(self, ship, way, dt):
        """Captains take way off her when there is land close ahead on the track she is making."""
        if getattr(ship, "_navigation_no_safe_heading", False):
            self.head_for_open_water(ship)
        ship._lookout = getattr(ship, "_lookout", 0.0) - dt
        if ship._lookout <= 0.0:
            ship._lookout = LOOKOUT_EVERY
            ahead = (ship.x + ship.vx * LOOKS_AHEAD_SECONDS, ship.y + ship.vy * LOOKS_AHEAD_SECONDS)
            radius = SHIP_COLLISION_RADII.get(ship.ship_type, PLAYER_RADIUS)
            ship._danger_ahead = way > SLOWEST_IN_DANGER and not self._navigation_segment_clear(
                (ship.x, ship.y), ahead, radius + 8.0, self.navigation_obstacles())
        return max(SLOWEST_IN_DANGER, way * 0.5) if getattr(ship, "_danger_ahead", False) else math.inf

    def heave_to(self, ship, dt):
        self.steer(ship, ship.heading, dt, speed=STILL)

    def make_for(self, ship, x, y, dt, press=1.0, speed=math.inf, yielding=True):
        """Take her to a place by the safe way round."""
        distance = math.hypot(x - ship.x, y - ship.y)
        if distance <= ON_STATION:
            self.heave_to(ship, dt)
            return
        radius = SHIP_COLLISION_RADII.get(ship.ship_type, PLAYER_RADIUS)
        margin = 18.0 if distance < 480.0 else 42.0 + min(55.0, distance * 0.028)
        heading = self.navigation_heading_for_vessel(ship, x, y, dt, clearance=radius + margin, horizon=3200.0, repath_interval=1.5)
        if yielding:
            heading = self.npc_yielding_heading(ship, heading, target_x=x, target_y=y)
        self.steer(ship, heading, dt, press, min(speed, self.speed_to_fetch(ship, x, y, distance)))

    def speed_to_fetch(self, ship, x, y, distance):
        """Slow enough that her turning circle does not carry her round and round the place she is making for."""
        if distance > COMING_TO_THE_MARK:
            return math.inf
        off_the_bow = math.radians(angle_difference(math.degrees(math.atan2(y - ship.y, x - ship.x)), ship.heading))
        across = abs(math.sin(off_the_bow)) if abs(off_the_bow) < math.pi / 2 else 1.0
        return max(SLOWEST_TURN, speed_to_turn_within(self.rig(ship), self.conditions(), distance * 0.45 / max(0.05, across)))

    def follow_course(self, ship, course, dt, target_player=False):
        """Sail a course that leads nowhere in particular, such as a chase or a fight, and keep her clear of land and other ships."""
        radius = SHIP_COLLISION_RADII.get(ship.ship_type, PLAYER_RADIUS)
        heading = self.npc_yielding_heading(ship, course.heading, target_player=target_player)
        heading = self.navigation_heading_for_course(ship, heading, dt, clearance=radius + 100.0, horizon=1900.0, repath_interval=1.5)
        self.steer(ship, heading, dt, course.press, course.speed)

    @staticmethod
    def station_course(ship, x, y, leader):
        """The course that brings her to a place beside another ship, and keeps her there as that ship moves."""
        want_x, want_y = leader.vx + (x - ship.x) / CLOSING_SECONDS, leader.vy + (y - ship.y) / CLOSING_SECONDS
        if math.hypot(x - ship.x, y - ship.y) <= ON_STATION and math.hypot(leader.vx, leader.vy) < BARELY_MOVING:
            return Course(ship.heading, speed=STILL)
        return Course(math.degrees(math.atan2(want_y, want_x)), speed=math.hypot(want_x, want_y))

    def follow_in_wake(self, ship, leader, dt):
        """Her place in the company is ashore, or there is land in the way, so she keeps near the leader until it isn't."""
        distance = math.hypot(leader.x - ship.x, leader.y - ship.y)
        if distance < WAKE:
            self.steer(ship, leader.heading, dt, speed=math.hypot(leader.vx, leader.vy) * distance / WAKE)
        else:
            self.make_for(ship, leader.x, leader.y, dt, speed=math.hypot(leader.vx, leader.vy) + (distance - WAKE) * 0.3)

    def keep_station(self, ship, x, y, leader, dt):
        radius = SHIP_COLLISION_RADII.get(ship.ship_type, PLAYER_RADIUS)
        if not self._navigation_segment_clear((ship.x, ship.y), (x, y), radius + 8.0, self.navigation_obstacles()):
            self.follow_in_wake(ship, leader, dt)
            return
        course = self.station_course(ship, x, y, leader)
        if math.hypot(x - ship.x, y - ship.y) > CLOSE_COMPANY:
            self.make_for(ship, x + leader.vx * CLOSING_SECONDS, y + leader.vy * CLOSING_SECONDS, dt, speed=course.speed, yielding=False)
        else:
            self.steer(ship, course.heading, dt, speed=course.speed)
