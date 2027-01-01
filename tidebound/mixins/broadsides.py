from dataclasses import dataclass

from ..common import *
from ..sailing import Course, canvas_push, oar_push, water_drag

CHALLENGE_RANGE = 680.0
LOST_TOUCH = 980.0
SIDE_BY_SIDE_PACE = 58.0
SEA_ROOM_AHEAD = 1500.0
CHANCE_OF_ACCEPTING = 0.8
LASTS = (26.0, 52.0)
LASTS_WITH_PLAYER = (16.0, 28.0)
TIME_TO_FORM_UP = 30.0
DRAWS_BREATH_FOR = (9.0, 24.0)
LEAVES_PLAYER_BE_FOR = (18.0, 40.0)
WHEEL_PUT_OVER = 55.0
CREW_FIGHTS_ON = 1.0
ROOM_TO_TURN_IN = 1.7
LOOKS_AHEAD = 3.5


@dataclass
class Engagement:
    """Two ships that have agreed to settle it side by side."""

    ships: tuple
    heading: float
    breaks_off: float
    first_heading: float
    formed_up: bool = False

    def opponent(self, ship):
        one, other = self.ships
        return other if ship is one else one

    def with_player(self, game):
        return any(ship is game for ship in self.ships)


class BroadsidesMixin:
    """Ships that lie side by side for a while and give each other their broadsides, then haul off to draw breath.

    It only bends the course of two ships that are fighting anyway. Everything else about the fight goes on as before,
    and either of them may think better of it.
    """

    def engagement_of(self, ship):
        return next((engagement for engagement in self.engagements if any(ship is member for member in engagement.ships)), None)

    def opponent_of(self, ship):
        engagement = self.engagement_of(ship)
        return engagement.opponent(ship) if engagement else None

    def side_by_side_course(self, ship, foe):
        """The course that lays her alongside an enemy and keeps her there, or None if they are fighting at arm's length."""
        ship.in_action_since = self.world_time
        engagement = self.engagement_of(ship) or self.offer_engagement(ship, foe)
        if engagement is None or engagement.opponent(ship) is not foe:
            return None
        if foe is self:
            engagement.heading = self.ship_heading
        angle = math.radians(engagement.heading)
        x, y, foe_vx, foe_vy, foe_heading = (getattr(foe, key) for key in ("x", "y", "vx", "vy", "heading"))
        ahead = (x - ship.x) * math.cos(angle) + (y - ship.y) * math.sin(angle)
        abeam = (y - ship.y) * math.cos(angle) - (x - ship.x) * math.sin(angle)
        room = self.room_between(ship, foe)
        if abs(angle_difference(foe_heading, engagement.heading)) > 50.0 or abs(angle_difference(ship.heading, engagement.heading)) > 50.0:
            room *= ROOM_TO_TURN_IN
        drawing_apart = ((foe_vy - ship.vy) * math.cos(angle) - (foe_vx - ship.vx) * math.sin(angle)) * math.copysign(1.0, abeam)
        gap = abs(abeam) + drawing_apart * LOOKS_AHEAD - room
        lean = clamp(gap * 0.17, -38.0, 38.0)
        pace = math.hypot(self.ship_vx, self.ship_vy) if foe is self else min(SIDE_BY_SIDE_PACE, *(self.easy_pace(member, engagement.heading) for member in engagement.ships))
        self.watch_engagement(engagement, abs(ahead) < 110.0 and abs(abeam) < room + 130.0)
        return Course(engagement.heading + math.copysign(lean, abeam), speed=max(0.0, pace + clamp(ahead * 0.16, -pace * 0.75, 45.0)))

    def keeps_her_distance(self, ship, foe):
        """False if the two of them are about to run foul of each other."""
        return self.distance_between(ship, foe) > self.room_between(ship, foe) * 0.72

    def room_between(self, ship, foe):
        """A ship's length of water, which is close enough to hear what they are shouting."""
        lengths = [SHIP_CLASSES[self.current_ship if member is self else member.ship_type]["length"] for member in (ship, foe)]
        return max(165.0, sum(lengths) / 2 * 1.08)

    def easy_pace(self, ship, heading):
        """What she makes on this heading without straining."""
        rig, conditions = self.rig(ship), self.conditions()
        push = canvas_push(rig, conditions, heading) if rig.canvas > 0.0 else oar_push(rig, conditions)
        return 0.8 * min(rig.speed, push / water_drag(conditions))

    def watch_engagement(self, engagement, abreast):
        if abreast and not engagement.formed_up:
            engagement.formed_up = True
            engagement.breaks_off = self.world_time + self.rng.uniform(*(LASTS_WITH_PLAYER if engagement.with_player(self) else LASTS))

    def offer_engagement(self, ship, foe):
        """A ship that is close to her enemy may try to fight him side by side, if he is willing and there is sea room."""
        if self.world_time < ship.next_engagement or self.distance_between(ship, foe) > CHALLENGE_RANGE or self.engagement_of(foe) is not None:
            return None
        if not self.will_stand_to(foe, ship):
            return None
        ship.next_engagement = self.world_time + self.rng.uniform(*DRAWS_BREATH_FOR)
        heading = self.ship_heading if foe is self else self.heading_to_fight_on(ship, foe)
        if heading is None or self.rng.random() > CHANCE_OF_ACCEPTING:
            return None
        engagement = Engagement((ship, foe), heading, self.world_time + TIME_TO_FORM_UP, heading)
        self.engagements.append(engagement)
        if isinstance(foe, PirateShip):
            foe.npc_target_name = ship.name
        elif isinstance(foe, TrafficShip):
            foe.combat_target_name = ship.name
        if foe is not self:
            foe.in_action_since = self.world_time
        return engagement

    def will_stand_to(self, foe, ship):
        """Whether the other captain would turn and fight this one, sooner than get away or go on with what he was doing."""
        if foe is self:
            return not self.in_boat() and not self.ship_is_disabled(self)
        if not self.fit_to_fight(foe) or self.is_running(foe) or self.world_time < foe.next_engagement:
            return False
        if isinstance(foe, FleetShip):
            return not foe.orders and foe.fleet_order != "hold_fire"
        if foe.orders or (foe.has("fleeing") and not foe.has("fighting")) or self.ship_to_come_alongside(foe) is not None:
            return False
        fighting_her = self.opponent_by_name(foe) is ship
        if isinstance(foe, PirateShip):
            return fighting_her or not foe.mission_target
        return fighting_her or isinstance(ship, PirateShip) and self.traffic_is_against(foe, ship)

    @staticmethod
    def is_running(ship):
        return bool(getattr(ship, "retreating", False) or getattr(ship, "running_from", ""))

    def opponent_by_name(self, ship):
        return self._combat_target_for_pirate(ship) if isinstance(ship, PirateShip) else self._combat_target_for_traffic(ship)

    def heading_to_fight_on(self, ship, foe):
        """A heading that suits both, with the wind in their sails and nothing in front of them. None if there is no such thing."""
        conditions, obstacles = self.conditions(), self.navigation_obstacles()
        radius = max(SHIP_COLLISION_RADII[member.ship_type] for member in (ship, foe)) + 60.0

        def clear(heading):
            angle = math.radians(heading)
            return all(self._navigation_segment_clear((member.x, member.y), (member.x + math.cos(angle) * SEA_ROOM_AHEAD, member.y + math.sin(angle) * SEA_ROOM_AHEAD), radius, obstacles)
                       for member in (ship, foe))

        def trouble(heading):
            turning = sum(abs(angle_difference(heading, member.heading)) for member in (ship, foe))
            return turning + 90.0 * (1.0 - math.cos(math.radians(heading - conditions.wind_angle)))

        between = ship.heading + angle_difference(foe.heading, ship.heading) / 2.0
        return next((heading % 360.0 for heading in sorted((between + step * 30.0 for step in range(12)), key=trouble) if clear(heading)), None)

    def update_engagements(self):
        standing = []
        for engagement in self.engagements:
            if self.still_engaged(engagement):
                standing.append(engagement)
                continue
            rest = LEAVES_PLAYER_BE_FOR if engagement.with_player(self) else DRAWS_BREATH_FOR
            for ship in engagement.ships:
                if ship is not self:
                    ship.next_engagement = self.world_time + self.rng.uniform(*rest)
        self.engagements = standing

    def still_engaged(self, engagement):
        one, other = engagement.ships
        if self.world_time >= engagement.breaks_off or self.distance_between(one, other) > LOST_TOUCH:
            return False
        for ship in engagement.ships:
            if ship is self:
                if self.docked_port or self.in_boat() or self.ship_is_disabled(self) or self.player_sinking_active:
                    return False
                if abs(angle_difference(self.ship_heading, engagement.first_heading)) > WHEEL_PUT_OVER:
                    return False
            elif not self.fit_to_fight(ship) or self.is_running(ship) or self.world_time - ship.in_action_since > CREW_FIGHTS_ON:
                return False
        return True
