"""Devices painted on flags and sails."""
import math


def draw_emblem(canvas, mark, symbol, field, place, depth, target=None):
    """place(along, across) finds a point on the cloth, measured from its middle. depth is the height of the cloth."""
    size = depth * 0.34
    if mark in {"skull", "crossbones"}:
        for slope in (-1, 1) if mark == "crossbones" else ():
            canvas.line(symbol, place(-size * 0.6, -slope * size * 0.9), place(size, slope * size * 0.9), size * 0.30, target)
        canvas.circle(symbol, place(-size * 0.15, 0), size * 0.62, target=target)
        canvas.line(symbol, place(0, 0), place(size * 0.62, 0), size * 0.58, target)
        for side in (-1, 1):
            canvas.circle(field, place(-size * 0.12, side * size * 0.24), size * 0.17, target=target)
    elif mark == "star":
        points = [
            place(math.cos(index * math.pi / 5) * size * (1.15 if index % 2 == 0 else 0.48),
                  math.sin(index * math.pi / 5) * size * (1.15 if index % 2 == 0 else 0.48))
            for index in range(10)
        ]
        canvas.polygon(symbol, points, target)
    elif mark == "cross":
        canvas.line(symbol, place(-size * 1.9, 0), place(size * 1.9, 0), size * 0.6, target)
        canvas.line(symbol, place(0, -size * 1.2), place(0, size * 1.2), size * 0.6, target)
    elif mark == "stripe":
        canvas.line(symbol, place(-size * 2.0, 0), place(size * 2.0, 0), size * 0.9, target)
    elif mark == "diamond":
        canvas.polygon(symbol, [place(-size * 1.2, 0), place(0, -size), place(size * 1.2, 0), place(0, size)], target)
    elif mark == "anchor":
        canvas.line(symbol, place(-size, 0), place(size, 0), size * 0.34, target)
        canvas.line(symbol, place(-size * 0.6, -size * 0.6), place(-size * 0.6, size * 0.6), size * 0.3, target)
        fluke = [place(size * 0.5 + bend * size * 0.7, across * size) for bend, across in ((0, -1), (0.7, -0.5), (1, 0), (0.7, 0.5), (0, 1))]
        canvas.outline(symbol, fluke, size * 0.3, False, target)
