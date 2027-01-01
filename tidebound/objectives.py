"""The things a mission can ask for. Some are counted as they happen, and some are looked up in the state of the world."""
import shlex
from dataclasses import dataclass, field

# kind: (the event that counts towards it, what to write in the log)
COUNTED = {
    "kills": ("", "Sink or take the ships you were sent after"),
    "destroy": ("destroyed", "Sink {target}"),
    "capture": ("boarding_captured", "Board and take {target}"),
    "board": ("boarding", "Board {target}"),
    "disable": ("disabled", "Cripple {target}"),
    "land": ("ashore", "Run a boat up the beach at {target}"),
    "repair": ("repaired", "Repair {target}"),
    "rescue": ("rescued", "Bring {target} aboard"),
    "escape": ("escaped", "Shake off {target}"),
    "hail": ("hailed", "Hail {target}"),
    "arrive": ("ship_arrived", "See {target} safely in"),
    "treasure": ("treasure_found", "Dig up {target}"),
    "visit_port": ("landing", "Put in at {target}"),
    "jobs": ("job_done", "Finish jobs from the board"),
    "sell": ("cargo_sold", "Sell {target}"),
    "buy": ("cargo_bought", "Buy {target}"),
    "event": ("", "{target}"),
}
# kind: what to write in the log
LOOKED_UP = {
    "explore": "Find {target} and close with the shore",
    "discover": "Find {target}",
    "reach": "Sail to {target}",
    "salvage": "Work the wreck of {target}",
    "discover_wreck": "Find the wreck of {target}",
    "gold": "Have {count} gold",
    "ships": "Have {count} ships under your command",
    "own_ship": "Command a {target}",
    "outfit": "Have {target} fitted",
    "cargo": "Carry {count} of {target}",
    "crew": "Have {count} hands aboard",
    "combat_rating": "Earn a combat rating of {count}",
    "standing": "Stand at {count} or better with {target}",
    "world_event": "{target}",
    "when": "{target}",
    "race": "Be first home",
}
NO_TASK = {"port", "route"}
TARGETLESS = {"kills", "gold", "ships", "crew", "combat_rating", "jobs", "race"}
ANYTHING = {
    "destroy": "an enemy", "capture": "a ship", "board": "a ship", "disable": "an enemy", "land": "any island", "repair": "the ship",
    "rescue": "the survivors", "escape": "whoever is after you", "hail": "another ship", "arrive": "her", "treasure": "a chest", "sell": "cargo", "buy": "cargo",
}


@dataclass
class Objective:
    kind: str
    target: str = ""
    count: float = 1.0
    text: str = ""
    optional: bool = False
    x: float | None = None
    y: float | None = None
    names: list = field(default_factory=list)

    @property
    def event(self):
        """The event that counts towards this, or an empty string."""
        return self.target if self.kind == "event" else COUNTED.get(self.kind, ("",))[0]

    def describe(self, have=None):
        wording = COUNTED[self.kind][1] if self.kind in COUNTED else LOOKED_UP.get(self.kind, "{target}")
        target = self.target or ANYTHING.get(self.kind, "")
        text = self.text or wording.format(target=target, count=f"{self.count:,.0f}")
        if have is not None and self.count > 1:
            text += f" ({min(have, self.count):,.0f} of {self.count:,.0f})"
        return text

    def counts(self, payload):
        """Whether an event of the right kind is the one that was asked for."""
        if self.kind != "event" and (payload.get("by_player") is False or payload.get("final") is False):
            return False
        if not self.names:
            return True
        about = {str(value).casefold() for value in payload.values() if isinstance(value, (str, int, float))}
        about.update(str(value).casefold() for value in payload.get("names", ()))
        return any(name.casefold() in about for name in self.names)


def parse_objective(words, text=""):
    """Read `objective [optional] <kind> ["target" ...] [count] [x y] [says "text"]`."""
    parts = shlex.split(words)
    optional = bool(parts) and parts[0] == "optional"
    parts = parts[1:] if optional else parts
    if not parts:
        raise ValueError("objective needs a kind")
    kind = parts[0].lower()
    if kind not in COUNTED and kind not in LOOKED_UP and kind not in NO_TASK:
        raise ValueError(f"unknown objective '{kind}' (known: {', '.join(sorted({*COUNTED, *LOOKED_UP, *NO_TASK}))})")
    if "says" in parts:
        split = parts.index("says")
        text, parts = " ".join(parts[split + 1:]), parts[:split]
    numbers, names = [], []
    for part in parts[1:]:
        try:
            numbers.append(float(part))
        except ValueError:
            names.append(part)
    objective = Objective(kind, " and ".join(names), text=text, optional=optional, names=names)
    if kind in {"reach", "rescue"} and len(numbers) >= 2:
        objective.x, objective.y = numbers[-2:]
        numbers = numbers[:-2]
    if numbers:
        objective.count = numbers[0]
    elif kind == "arrive":
        objective.count = float(max(1, len(names)))
    if not names and kind not in TARGETLESS and kind not in ANYTHING and kind not in NO_TASK and kind != "reach":
        raise ValueError(f"objective {kind} needs to say what")
    return objective
