"""What is known about every island: its size and shape, its harbours, and whether it can be found."""
import math
from dataclasses import dataclass, field

from .geometry import nearest_polygon_edge, point_in_polygon
from .island_features import build_island_features

SMALL, LARGE = 900.0, 4200.0


@dataclass
class Island:
    name: str
    polygon: list
    kind: str = "island"
    region: str = ""
    description: str = ""
    harbours: list = field(default_factory=list)
    hidden: bool = False
    discoverable: bool = True
    found: bool = False
    terrain: str = ""
    volcano: float = 0.0

    def __post_init__(self):
        if not self.terrain:
            self.terrain = build_island_features([self.polygon], seed=round(sum(x + y for x, y in self.polygon[:3])))[0]["style"]
        self.measure()

    def measure(self):
        """Work out everything that follows from the outline. Call it again if the outline changes."""
        xs, ys = [x for x, _ in self.polygon], [y for _, y in self.polygon]
        sides = list(zip(self.polygon, [*self.polygon[1:], self.polygon[0]]))
        self.bounds = (min(xs), min(ys), max(xs), max(ys))
        self.width, self.height = self.bounds[2] - self.bounds[0], self.bounds[3] - self.bounds[1]
        self.centre = (sum(xs) / len(xs), sum(ys) / len(ys))
        self.area = abs(sum(ax * by - bx * ay for (ax, ay), (bx, by) in sides)) / 2
        self.coastline = sum(math.dist(start, end) for start, end in sides)
        self.shape = self.describe_shape()
        breadth = min(self.width, self.height)
        self.size = "small" if breadth < SMALL else "large" if breadth > LARGE else "middling"

    def describe_shape(self):
        """round, oval, long, or ragged when the coast is much longer than the area needs."""
        roundness = 4 * math.pi * self.area / max(1.0, self.coastline ** 2)
        longest, shortest = max(self.width, self.height), max(1.0, min(self.width, self.height))
        if longest / shortest >= 1.9:
            return "long"
        if roundness < 0.62:
            return "ragged"
        return "round" if longest / shortest < 1.25 else "oval"

    @property
    def inhabited(self):
        return bool(self.harbours)

    @property
    def charted(self):
        return self.discoverable and not self.hidden

    def nearest_shore(self, x, y):
        """(point, distance) of the nearest piece of coast."""
        return nearest_polygon_edge(x, y, self.polygon)

    def contains(self, x, y):
        return point_in_polygon((x, y), self.polygon)

    def is_within(self, x, y, reach):
        left, top, right, bottom = self.bounds
        return left - reach <= x <= right + reach and top - reach <= y <= bottom + reach and (
            self.contains(x, y) or self.nearest_shore(x, y)[1] <= reach)

    def properties(self):
        """Everything a mission can ask about an island."""
        return {
            "name": self.name, "kind": self.kind, "region": self.region, "description": self.description, "terrain": self.terrain,
            "x": self.centre[0], "y": self.centre[1], "width": self.width, "height": self.height, "area": self.area,
            "coastline": self.coastline, "shape": self.shape, "size": self.size, "harbours": list(self.harbours),
            "harbour_count": len(self.harbours), "inhabited": self.inhabited, "hidden": self.hidden,
            "discoverable": self.discoverable, "found": self.found, "charted": self.charted,
        }
