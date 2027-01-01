from dataclasses import asdict, dataclass, field, fields


@dataclass
class MissionProgress:
    """How far the captain has got with one mission. There is one of these for every mission in hand."""

    mission_id: str
    origin_port: str = ""
    reward: int = 0
    script_reward: int = 0
    waypoint_index: int = 0
    counts: list = field(default_factory=list)
    done: list = field(default_factory=list)
    returning: bool = False
    completion_started: bool = False
    departed: bool = False
    ships_spawned: bool = False
    deadline_total: float = 0.0
    deadline_remaining: float = 0.0
    warnings_given: int = 0
    scenes_played: list = field(default_factory=list)
    arrivals: list = field(default_factory=list)
    lost_ships: list = field(default_factory=list)
    race_place: int = 0

    def prepare(self, objectives):
        """Keep one tally for each objective, however many the mission had when this was saved."""
        self.counts = [*self.counts, *[0.0] * len(objectives)][:len(objectives)]
        self.done = [*self.done, *[False] * len(objectives)][:len(objectives)]
        return self

    def for_save(self):
        return asdict(self)

    @classmethod
    def from_save(cls, data):
        names = {item.name for item in fields(cls)}
        return cls(**{key: value for key, value in data.items() if key in names})
