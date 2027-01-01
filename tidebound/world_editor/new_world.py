"""A world from nothing: one island, one harbour, and everything that the game needs to know besides."""
from pathlib import Path

from . import outlines
from .chart import Chart
from .document import WorldDocument, WorldDocumentError, folder_name, parse_json

BEGINNINGS = Path(__file__).with_name("new_world.mare")
SIZES = {"Small": (12000, 8500), "Medium": (18000, 12500), "Large": (30000, 20000)}
SCATTERED = {"None": 0, "A few": 6, "Many": 20}


def new_world(name, folder, harbour="First Harbour", size="Medium", islands="None", seed=None):
    document = WorldDocument(parse_json(BEGINNINGS.read_text(encoding="utf-8")), world_id=folder_name(folder))
    objects = document.objects
    width, height = SIZES[size]
    objects["WORLD_SETTINGS"].update(WORLD_NAME=name, MAP_DESIGN_WIDTH=width, MAP_DESIGN_HEIGHT=height)
    x, y = width * 0.3, height * 0.5
    region = objects["DEFAULT_WORLD_REGION"]
    objects["REGION_MAP_LABEL_DATA"] = [{"label": region.upper(), "region": region, "fallback": [x, y], "offset": [0, -1100]}]
    chart = Chart(document)
    chart.change(chart.add_island, outlines.random_coast(x, y, 620.0, 440.0, seed), "Home Island")
    chart.change(chart.add_harbour, x, y + 600.0, harbour)
    if SCATTERED[islands]:
        chart.change(chart.scatter_islands, SCATTERED[islands], seed)
    document.undo_stack.clear()
    return document


def create_world(parent, name, folder, **choices):
    """Make a world and write it down, ready to be opened by the editor or played."""
    place = Path(parent) / folder_name(folder)
    if not folder_name(folder):
        raise WorldDocumentError("The folder needs a name, in plain letters and numbers.")
    if place.exists():
        raise WorldDocumentError(f"There is already a folder called {place.name}.")
    document = new_world(name, folder, **choices)
    document.save(place / "world.mare")
    return document
