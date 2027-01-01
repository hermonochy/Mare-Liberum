"""What is known about the place that is chosen on the chart, or about the world if nothing is."""
from tkinter import ttk

from . import catalogue, factions, outlines
from .catalogue import Field
from .forms import Form
from .theme import Scroller

KINDS = {"island": "Island", "treasure": "Treasure isle", "reef": "Reef", "harbour": "Harbour", "wreck": "Shipwreck", "region": "Region"}
NUMBER, PICKS = Field("number", low=10), Field("picks", "service", "Services")


class PlacePanel(ttk.Frame):
    def __init__(self, parent, desk):
        super().__init__(parent)
        self.desk, self.place, self.form, self.shape, self.name_box = desk, None, None, None, None
        self.scroller = Scroller(self)
        self.scroller.pack(fill="both", expand=True)

    @property
    def chart(self):
        return self.desk.chart

    def show(self, place):
        moved_on = (place and place.id) != (self.place and self.place.id)
        self.place = place
        shape = self.shape_of(place)
        if shape == self.shape:
            self.form.refresh()
            return
        for child in self.scroller.body.winfo_children():
            child.destroy()
        self.form = Form(self.scroller.body, self.desk)
        self.form.pack(fill="x", anchor="n")
        if place is None:
            self.world_form()
        else:
            self.form.heading(KINDS[place.kind])
            self.name_box = self.form.add("Name", catalogue.TEXT, lambda: self.place.name, lambda name: self.desk.rename(self.place, name))
            getattr(self, f"{place.kind}_form")(place)
            self.form.heading("")
            self.form.buttons(("Show it", lambda: self.desk.map.centre_on(self.place)), ("Make a copy", self.desk.duplicate), ("Delete", self.desk.delete))
        self.shape = shape
        if moved_on:
            self.scroller.to_top()

    def shape_of(self, place):
        """What the panel depends on, besides the values that its editors show."""
        if place is None:
            return "world"
        objects = self.desk.objects
        known = [name for name in ("PORT_CURIOSITIES", "PORT_SETTLEMENT_PROFILES") if place.name in objects.get(name, {})] if place.kind == "harbour" else []
        harbours = [harbour.name for harbour in self.chart.harbours_on(place)] if place.kind == "island" else []
        return place.id, place.name if harbours or known else place.name == "Unnamed island", known, harbours, objects["STARTING_PORT_NAME"] == place.name

    def begin_naming(self):
        if self.name_box is not None and self.place is not None:
            self.name_box.entry.focus_set()
            self.name_box.entry.selection_range(0, "end")

    def where_it_is(self):
        self.form.add("Place", Field("numbers"), lambda: [round(self.place.x, 1), round(self.place.y, 1)],
                      lambda to: self.desk.change(self.chart.move, self.place, to[0] - self.place.x, to[1] - self.place.y), ("REEF_ANCHORS", 0))

    def outline_rows(self):
        def size(axis):
            left, top, right, bottom = outlines.bounds(self.place.outline)
            return round((right - left, bottom - top)[axis], 1)

        def resize(axis, wanted):
            factors = [1.0, 1.0]
            factors[axis] = wanted / max(1.0, size(axis))
            self.desk.change(self.chart.reshape, self.place, outlines.stretched(self.place.outline, *factors))

        def shaped(shape, *arguments):
            return lambda: self.desk.change(self.chart.reshape, self.place, shape(self.place.outline, *arguments))

        def another():
            left, top, right, bottom = outlines.bounds(self.place.outline)
            coast = outlines.random_coast((left + right) / 2, (top + bottom) / 2, (right - left) / 2, (bottom - top) / 2, points=max(12, min(40, len(self.place.outline))))
            self.desk.change(self.chart.reshape, self.place, coast)
        self.form.heading("Shape")
        self.where_it_is()
        self.form.add("Width", NUMBER, lambda: size(0), lambda wanted: resize(0, wanted))
        self.form.add("Height", NUMBER, lambda: size(1), lambda wanted: resize(1, wanted))
        self.form.buttons(("Move points", lambda: self.desk.use_tool("coast")), ("Redraw it", lambda: self.desk.use_tool("draw")), ("New shape", another),
                          ("Bigger", shaped(outlines.scaled, 1.1)), ("Smaller", shaped(outlines.scaled, 1 / 1.1)), ("Smoother", shaped(outlines.smoothed)),
                          ("Turn left", shaped(outlines.rotated, -15)), ("Turn right", shaped(outlines.rotated, 15)), ("Rougher", shaped(outlines.roughened, len(self.place.outline))))

    def island_form(self, place):
        self.outline_rows()
        self.form.heading("Harbours")
        for harbour in self.chart.harbours_on(place):
            self.form.buttons((harbour.name, lambda harbour=harbour: self.desk.select(harbour.id, show=True)))
        self.form.buttons(("Add a harbour", lambda: self.desk.change(self.chart.add_harbour_on, self.place, naming=True)))
        self.exploration(place)

    def exploration(self, place):
        self.form.heading("Exploring")
        if place.name == "Unnamed island":
            self.form.note("Give it a name, and then you can say what it is like.")
            return
        for key, blank in (("hidden", place.kind == "treasure"), ("discoverable", True), ("description", ""), ("terrain", ""), ("volcano", 0)):
            self.form.add(catalogue.title_of(("ISLAND_PROPERTIES", "*", key)), catalogue.look_up("fields", ("ISLAND_PROPERTIES", "*", key)),
                          lambda key=key, blank=blank: self.desk.look(("ISLAND_PROPERTIES", self.place.name, key), blank),
                          lambda value, key=key, blank=blank: self.desk.put(("ISLAND_PROPERTIES", self.place.name, key), None if value == blank else value))

    def treasure_form(self, place):
        self.outline_rows()
        self.row_of_data("STARTING_TREASURE_DATA", place, (0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13))
        self.exploration(place)

    def reef_form(self, place):
        self.outline_rows()

    def wreck_form(self, place):
        self.where_it_is()
        self.row_of_data("SHIPWRECK_DATA", place, (0, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13))

    def row_of_data(self, table, place, columns):
        self.form.heading("Particulars")
        for column in columns:
            self.form.value((table, place.key[0], column))

    def region_form(self, place):
        self.form.value(("REGION_MAP_LABEL_DATA", place.key[0], "label"))
        self.where_it_is()
        self.form.note("It follows the middle of its harbours. Drag it to put it somewhere else.")

    def harbour_form(self, place):
        desk, chart, form = self.desk, self.chart, self.form
        name = place.name

        def change_faction(faction):
            desk.change(lambda place: factions.set_harbour_faction(desk.objects, place.name, faction) or place.id, self.place)
        profile = ("PORT_SERVICE_DATA", name)
        form.add("Faction", catalogue.FACTION, lambda: self.place.record.faction, change_faction)
        form.add("Region", catalogue.REGION, lambda: self.place.record.region, lambda region: desk.change(lambda place: chart.describe_harbour(place, region=region), self.place))
        form.add("Description", catalogue.LONG, lambda: self.place.record.description, lambda text: desk.change(lambda place: chart.describe_harbour(place, description=text), self.place))
        if desk.objects["STARTING_PORT_NAME"] == name:
            form.note("The voyage begins here.")
        else:
            form.buttons(("Begin the voyage here", lambda: desk.change(chart.start_voyage_at, name)))
        form.heading("The harbour itself")
        self.where_it_is()
        form.add("Faces", Field("number", help="0 is east, 90 is south."), lambda: round(self.place.record.heading % 360.0, 1), lambda heading: desk.change(chart.turn_harbour, self.place, heading))
        form.value((*profile, "prosperity"), blank=50)
        form.value((*profile, "cannon_count"), blank=0)
        form.value((*profile, "harbour"), blank="", optional=True)
        form.heading("What can be done there")
        form.add("Services", PICKS, lambda: [key for key, open in desk.look((*profile, "services"), {}).items() if open],
                 lambda chosen: desk.put((*profile, "services"), {key: key in chosen for key in catalogue.choices(desk.objects, "service")}))
        form.value((*profile, "shipyards"), blank=[])
        form.value((*profile, "outfitter_categories"), blank=[])
        form.heading("What is seen and heard")
        form.value(("PORT_GREETING_TEXT", name), "On arriving", blank="", optional=True)
        form.value(("PORT_NEWS_TEXT", name), "News", blank="", optional=True)
        form.value(("PORT_VISTAS", name), "Picture", blank="", optional=True)
        self.part_of_its_own("PORT_CURIOSITIES", "Who is about", "Somebody with something to offer",
                             lambda: catalogue.blank_entry(desk.objects, ("PORT_CURIOSITIES", name)))
        self.part_of_its_own("PORT_SETTLEMENT_PROFILES", "The town", "A town unlike the others", lambda: desk.objects["SETTLEMENT_PROFILES"][self.place.record.faction])

    def part_of_its_own(self, section, label, words, blank):
        """Something that only a few harbours have. Until it has one, there is a button to begin with."""
        path = (section, self.place.name)

        def begin():
            self.desk.put(path, blank())
            self.desk.open_data(path)
        if self.desk.look(path) is None:
            self.form.buttons((words, begin))
        else:
            self.form.link(label, path, catalogue.summary_of(self.desk.look(path)))
            self.form.buttons((f"Remove: {label.lower()}", lambda: self.desk.put(path, None)))

    def world_form(self):
        desk, form = self.desk, self.form
        form.heading("This world")
        for key in ("WORLD_NAME", "MAP_DESIGN_WIDTH", "MAP_DESIGN_HEIGHT", "SEA_COLOUR", "IS_DEFAULT_WORLD"):
            form.value(("WORLD_SETTINGS", key), blank=False if key == "IS_DEFAULT_WORLD" else None)
        form.heading("The voyage begins")
        form.add("At", catalogue.HARBOUR, lambda: desk.objects["STARTING_PORT_NAME"], lambda name: desk.change(self.chart.start_voyage_at, name, keep=True))
        for section, label in (("STARTING_SHIP_CLASS", "Ship"), ("STARTING_SHIP_NAME", "Her name"), ("STARTING_GOLD", "Gold")):
            form.value((section,), label, help="")
        form.heading("Filling the sea")
        form.buttons(("Scatter 5 islands", lambda: desk.scatter(5)), ("Scatter 20", lambda: desk.scatter(20)))
        form.note("They go wherever there is room, and can be moved, reshaped, named and deleted like any other.")
        form.heading("Getting about")
        form.note("Click on anything to choose it, and its particulars appear here. Double-click on it, or press F2, to give it another name. "
                  "Drag the sea to move the chart, and turn the wheel to see more or less of it.")
