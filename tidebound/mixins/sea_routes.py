import heapq

from ..common import *

SQUARE = 480.0
OFFING = 210.0
CLOSE_TO_MARK = 430.0
PILOTAGE_WATERS = 1500.0
MOST_SQUARES_TRIED = 30000
NEIGHBOURS = [(x, y, math.hypot(x, y)) for x in (-1, 0, 1) for y in (-1, 0, 1) if x or y]


class SeaRoutesMixin:
    """Long courses across the chart, round whole islands. NavigationMixin looks after the last mile and everything close to."""

    def square_is_open(self, square):
        obstacles = self.navigation_obstacles()
        if getattr(self, "_open_squares_for", None) is not obstacles:
            self._open_squares_for, self._open_squares = obstacles, {}
        known = self._open_squares.get(square)
        if known is None:
            x, y = square[0] * SQUARE, square[1] * SQUARE
            known = 0.0 < x < WORLD_WIDTH and 0.0 < y < WORLD_HEIGHT and self._navigation_point_clear(x, y, OFFING, obstacles)
            self._open_squares[square] = known
        return known

    def open_square_near(self, x, y):
        """The open square nearest to a place that may be a harbour or a beach."""
        centre = round(x / SQUARE), round(y / SQUARE)
        for ring in range(7):
            ringed = [(centre[0] + dx, centre[1] + dy) for dx in range(-ring, ring + 1) for dy in range(-ring, ring + 1) if max(abs(dx), abs(dy)) == ring]
            found = [square for square in ringed if self.square_is_open(square)]
            if found:
                return min(found, key=lambda square: math.hypot(square[0] * SQUARE - x, square[1] * SQUARE - y))
        return None

    def sea_route(self, start, goal):
        """Marks to steer for, one after another, ending at the goal."""
        first, last = self.open_square_near(*start), self.open_square_near(*goal)
        if first is None or last is None or first == last:
            return [goal]
        best, came_from, edge = {first: 0.0}, {}, [(0.0, first)]
        tried = set()
        while edge and len(tried) < MOST_SQUARES_TRIED:
            _, square = heapq.heappop(edge)
            if square == last:
                break
            if square in tried:
                continue
            tried.add(square)
            for dx, dy, step in NEIGHBOURS:
                beyond = square[0] + dx, square[1] + dy
                if beyond in tried or not self.square_is_open(beyond):
                    continue
                if dx and dy and not (self.square_is_open((square[0] + dx, square[1])) and self.square_is_open((square[0], square[1] + dy))):
                    continue
                cost = best[square] + step
                if cost < best.get(beyond, math.inf):
                    best[beyond], came_from[beyond] = cost, square
                    heapq.heappush(edge, (cost + math.dist(beyond, last) * 1.04, beyond))
        if last not in came_from:
            return [goal]
        path = [last]
        while path[-1] in came_from:
            path.append(came_from[path[-1]])
        return [*((x * SQUARE, y * SQUARE) for x, y in self.straighten(path[::-1])[1:-1]), goal]

    def straighten(self, path):
        """Keep only the squares where the course has to change."""
        kept = [path[0]]
        while kept[-1] != path[-1]:
            here = path.index(kept[-1])
            ahead = len(path) - 1
            while ahead > here + 1 and not self.open_between(path[here], path[ahead]):
                ahead = here + 1 + (ahead - here - 1) // 2
            kept.append(path[ahead])
        return kept

    def open_between(self, start, end):
        steps = max(1, math.ceil(math.dist(start, end) * 1.5))
        return all(self.square_is_open((round(start[0] + (end[0] - start[0]) * index / steps), round(start[1] + (end[1] - start[1]) * index / steps)))
                   for index in range(steps + 1))

    def next_mark(self, ship, x, y, here=None):
        """Where to steer now on the way to somewhere that may be a long way off."""
        here = here or (ship.x, ship.y)
        if math.dist(here, (x, y)) < PILOTAGE_WATERS:
            ship._sea_route = []
            return x, y
        route, goal = getattr(ship, "_sea_route", []), getattr(ship, "_sea_route_goal", None)
        if not route or goal is None or math.dist(goal, (x, y)) > PILOTAGE_WATERS:
            route = self.sea_route(here, (x, y))
            ship._sea_route, ship._sea_route_goal = route, (x, y)
        while len(route) > 1 and math.dist(here, route[0]) < CLOSE_TO_MARK:
            route.pop(0)
        return route[0]
