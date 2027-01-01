"""How ships move. Every ship afloat obeys this, whoever is at the helm."""
import math
from typing import NamedTuple

from .geometry import clamp

CANVAS_PUSH = 51.0
OAR_PUSH = 0.30
LEAST_WIND = 0.075
TRIM_UP = 0.58
TRIM_DOWN = 0.75
WATER_DRAG = 0.115
ROUGH_WATER_DRAG = 0.24
LEEWAY_DRAG = 0.92
ROUGH_LEEWAY_DRAG = 1.1
BACKING_DRAG = 1.6
RIGGING_PUSH_PER_LEVEL = 0.10
RIGGING_SPEED_PER_LEVEL = 0.08
RUDDER_TURN_PER_LEVEL = 0.12
BOAT_TURNS_ON_THE_SPOT = 26.0


class Rig(NamedTuple):
    """What a ship can do with the hull, the fittings and the hands she has."""

    speed: float
    turn: float
    canvas: float
    oars: float
    spin: float = 0.0


class Conditions(NamedTuple):
    """The wind and the sea, which are the same for everybody."""

    wind_angle: float
    wind: float
    turning: float
    roughness: float
    seconds: float


class Helm(NamedTuple):
    """What the captain asks for. Rudder runs from -1 (port) to 1 (starboard); sail and backing run from 0 to 1."""

    rudder: float = 0.0
    sail: float = 0.0
    rowing: bool = False
    backing: float = 0.0


class Course(NamedTuple):
    """What a captain has decided: a heading, the share of canvas to carry on it, and a speed that is fast enough."""

    heading: float
    press: float = 1.0
    speed: float = math.inf


def handling(stats, fittings, crew_efficiency, morale, loyalty, rowers):
    """Speed, turn, canvas and oars for a class of ship, as fitted out and manned."""
    spirit = 0.88 + 0.0012 * clamp(float(morale), 0.0, 100.0) + 0.0004 * clamp(float(loyalty), 0.0, 100.0)
    return {
        "speed": stats["speed"] * fittings["speed"] * spirit * crew_efficiency,
        "turn": stats["turn"] * fittings["turn"] * spirit * crew_efficiency,
        "sail_force": fittings["sail_force"] * stats.get("base_sail_force", 1.0) * crew_efficiency,
        "oar_power": stats.get("oar_power", 34.0) * math.sqrt(max(0.0, rowers) / max(1, int(stats.get("minimum_rowers", 1)))) * spirit,
    }


def rig_of(abilities, upgrades, is_boat):
    rigging, rudder = upgrades.get("rigging", 0), upgrades.get("rudder", 0)
    return Rig(
        speed=abilities["speed"] * (1.0 + rigging * RIGGING_SPEED_PER_LEVEL),
        turn=abilities["turn"] * (1.0 + rudder * RUDDER_TURN_PER_LEVEL),
        canvas=abilities["sail_force"] * (1.0 + rigging * RIGGING_PUSH_PER_LEVEL),
        oars=abilities["oar_power"],
        spin=BOAT_TURNS_ON_THE_SPOT if is_boat else 0.0,
    )


def turning_rate(rig, conditions, speed):
    """Degrees a second with the rudder hard over."""
    return (7.0 + min(speed, 170.0) * 0.19) * rig.turn * conditions.turning + rig.spin


def speed_to_turn_within(rig, conditions, radius):
    """The most way she can carry and still turn in a circle of this radius."""
    agility = math.radians(rig.turn * conditions.turning) * radius
    return 7.0 * agility / (1.0 - 0.19 * agility) if 0.19 * agility < 1.0 else math.inf


def wind_in_sails(heading, conditions):
    return max(LEAST_WIND, 0.5 + 0.5 * math.cos(math.radians(heading - conditions.wind_angle)))


def canvas_push(rig, conditions, heading):
    """The push of every sail she has, on this heading."""
    return CANVAS_PUSH * wind_in_sails(heading, conditions) * conditions.wind * rig.canvas


def oar_push(rig, conditions):
    return rig.oars * OAR_PUSH * (0.90 + 0.10 * (0.5 + 0.5 * math.sin(conditions.seconds * 8.0)))


def water_drag(conditions):
    return WATER_DRAG + conditions.roughness * ROUGH_WATER_DRAG


def trim(sail_setting, asked, dt):
    """Canvas takes time to set and to hand."""
    return clamp(sail_setting + clamp(asked - sail_setting, -TRIM_DOWN * dt, TRIM_UP * dt), 0.0, 1.0)


def make_way(heading, vx, vy, rig, helm, conditions, dt):
    """Her heading and velocity after one step."""
    heading = (heading + clamp(helm.rudder, -1.0, 1.0) * turning_rate(rig, conditions, math.hypot(vx, vy)) * dt) % 360.0
    angle = math.radians(heading)
    ahead_x, ahead_y = math.cos(angle), math.sin(angle)
    under_oars_alone = rig.canvas <= 0.0
    push = oar_push(rig, conditions) * (helm.sail if under_oars_alone else 1.0) if helm.rowing else 0.0
    push += canvas_push(rig, conditions, heading) * helm.sail
    vx += ahead_x * push * dt
    vy += ahead_y * push * dt
    backing = BACKING_DRAG * clamp(helm.backing, 0.0, 1.0)
    headway = (vx * ahead_x + vy * ahead_y) * math.exp(-(water_drag(conditions) + backing) * dt)
    leeway = (vy * ahead_x - vx * ahead_y) * math.exp(-(LEEWAY_DRAG + conditions.roughness * ROUGH_LEEWAY_DRAG + backing) * dt)
    vx, vy = ahead_x * headway - ahead_y * leeway, ahead_y * headway + ahead_x * leeway
    speed = math.hypot(vx, vy)
    if speed > rig.speed:
        vx, vy = vx * rig.speed / speed, vy * rig.speed / speed
    return heading, vx, vy
