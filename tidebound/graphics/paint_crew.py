"""Worker processes that paint terrain, so that the ship never has to wait for an island."""
import multiprocessing
import os
from collections import namedtuple

import pygame

from .terrain_painter import TILE

MOST_WORKERS = 3
TILES_IN_HAND = 2
TILES_TAKEN_IN_A_FRAME = 8

Finished = namedtuple("Finished", "key edition surface")


def workers_available():
    if multiprocessing.parent_process() is not None:
        return 0
    return max(0, min(MOST_WORKERS, (os.cpu_count() or 1) - 1))


def paint_for_others(line, texture_folder, water_plan, tints):
    """The life of one worker: take surveys and tile keys from the line, and send back pictures."""
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    os.environ["SDL_NO_SIGNAL_HANDLERS"] = "1"  # Otherwise SDL swallows the order to stop, and the game could never close.
    pygame.display.init()
    pygame.display.set_mode((1, 1))
    from .terrain_painter import TerrainPainter
    from .textures import TextureLibrary
    from .waters import Waters

    textures = TextureLibrary(texture_folder)
    painter, edition = TerrainPainter(textures, Waters(textures, *water_plan), tints), 0
    try:
        line.send("ready")
        while (order := line.recv()) is not None:
            if order[0] == "survey":
                _, news, edition = order
                painter.survey(news)
                continue
            key = order[1]
            painting = painter.paint_tile(*key)
            while True:
                try:
                    next(painting)
                except StopIteration as finished:
                    picture = finished.value
                    break
            if picture is None:
                line.send((key, edition, None, ""))
                continue
            layout = "RGB" if pygame.transform.average_color(picture)[3] == 255 else "RGBA"
            line.send((key, edition, pygame.image.tobytes(picture, layout), layout))
    except (EOFError, OSError, KeyboardInterrupt):
        pass


class Worker:
    def __init__(self, context, arguments):
        self.line, far_end = context.Pipe()
        self.process = context.Process(target=paint_for_others, args=(far_end, *arguments), name="MareLiberumPainter", daemon=True)
        self.process.start()
        far_end.close()
        self.ready = False
        self.surveyed = None
        self.in_hand = set()


class PaintCrew:
    """Hands out tiles to the workers and gathers what they have finished. If they all fail, nobody is left to ask."""

    def __init__(self, texture_folder, water_plan, tints, count=None):
        self.workers = []
        self.edition = 0
        self.survey = None
        context = multiprocessing.get_context("spawn")
        try:
            for _ in range(workers_available() if count is None else count):
                self.workers.append(Worker(context, (texture_folder, water_plan, tints)))
        except (OSError, RuntimeError, ValueError):
            self.close()

    @property
    def at_work(self):
        return any(worker.ready for worker in self.workers)

    def take_survey(self, survey):
        self.survey = survey
        self.edition += 1

    def request(self, keys):
        """Give out as many of these tiles as the crew has hands for, in order."""
        taken = {key for worker in self.workers for key in worker.in_hand}
        waiting = iter(key for key in keys if key not in taken)
        for _ in range(TILES_IN_HAND):
            for worker in sorted(self.workers, key=lambda worker: len(worker.in_hand)):
                if worker.ready and len(worker.in_hand) < TILES_IN_HAND:
                    key = next(waiting, None)
                    if key is None:
                        return
                    self.send(worker, key)

    def send(self, worker, key):
        try:
            if worker.surveyed is not self.survey:
                worker.line.send(("survey", self.survey.news_since(worker.surveyed), self.edition))
                worker.surveyed = self.survey
            worker.line.send(("tile", key))
            worker.in_hand.add(key)
        except (OSError, ValueError):
            self.dismiss(worker)

    def collect(self):
        """The tiles finished since last time, up to as many as can be turned into pictures within a frame."""
        finished = []
        for worker in list(self.workers):
            try:
                while len(finished) < TILES_TAKEN_IN_A_FRAME and worker.line.poll():
                    message = worker.line.recv()
                    if message == "ready":
                        worker.ready = True
                        continue
                    key, edition, data, layout = message
                    worker.in_hand.discard(key)
                    surface = None
                    if data is not None:
                        picture = pygame.image.frombuffer(data, (TILE, TILE), layout)
                        surface = picture.convert() if layout == "RGB" else picture.convert_alpha()
                    finished.append(Finished(key, edition, surface))
            except (EOFError, OSError):
                self.dismiss(worker)
        return finished

    def dismiss(self, worker):
        if worker in self.workers:
            self.workers.remove(worker)
            worker.line.close()
            worker.process.terminate()

    def close(self):
        for worker in list(self.workers):
            try:
                worker.line.send(None)
            except (OSError, ValueError):
                pass
            self.dismiss(worker)
