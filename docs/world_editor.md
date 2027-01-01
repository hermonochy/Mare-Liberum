# The World Editor

```bash
python editor.py                          # choose a world, or make a new one
python editor.py world/isles_of_ember     # open that one
```

It needs Tk, which comes with Python on Windows and macOS. On Linux it may be a package of its own, such as `python3-tk`.

The editor can change everything in a `world.mare` file. Missions are written by hand, in the way that [mission scripting](./mission_scripting.md) describes. The editor only touches them to change a name that they mention.

## A new world

**World > New world** asks for a name, a size, what to call the first harbour, and how many empty islands to scatter about. No other world is used as a model. There are three plain factions, the usual goods and ships, and one island with a harbour and a sloop lying in it. It can be played at once.

## The chart

Click on anything to choose it. Its particulars appear on the right, with its name at the top. Drag the sea to move the chart, and turn the wheel to see more or less of it. If nothing is chosen, the right-hand side is about the world itself.

| Tool | Key | What it does |
| --- | --- | --- |
| Select | **V** | Choose and drag. Drag the corners of an island to change its size, or the round handle to turn it |
| Coast | **C** | Drag the points of a coast. Drag the line between two points to add one. Hold **Shift** to pull the neighbouring points along. Right-click or **Delete** takes a point away |
| Draw | **D** | Draw a loop in open water to make an island. Start and finish on the coast of an island to redraw the stretch between |
| Island, Harbour, Reef, Wreck, Treasure, Region | **I H R W T G** | Click to put one down, then type its name |

This works for every island: the ones with a hand-drawn coast, the ones that the game used to grow from a seed, the large ones with several harbours, cays, treasure isles and reefs. Before the first change to a chart, the editor writes down where everything on it is, so that moving one thing never disturbs another.

An island's panel says whether it's **hidden**, and so on no chart until somebody finds it, and whether it's **discoverable** at all. One that isn't is drawn pale, with a broken line round it. It and its harbours won't be in the game until [a mission says so](./mission_scripting.md#islands).

A harbour always stands on a coast. Drag it along its island, or across to another one. It faces out to sea by itself, and **Faces** turns it. If its island is reshaped, it stays on the shore.

Other keys: **F2** renames, **Delete** deletes, **Ctrl+D** copies, the arrows nudge, **F** shows what is chosen, **0** shows the whole chart, and **Ctrl+Z** and **Ctrl+Y** undo and redo. On a Mac, use **Cmd**.

## Names

Double-click on a place, on the chart or in the list, and type. The name changes everywhere that it is mentioned: in the other tables, in the middle of a description, and in the world's missions when you save. If you undo it after saving and save again, the missions are changed back.

## World data

Everything else is here, sorted by what it is for. **Find** looks at the words inside the sections as well as at their names. Lists have buttons to add, copy, remove and reorder. Fields that name something else, such as a harbour or a ship class, offer what there is to choose from. Renaming a shipyard or a kind of goods changes everything that points to it.

**Edit as text** shows any part of the world as it stands in the file, for whatever is quicker to type.

## Factions

A faction is spread over a dozen sections. This page gathers it into one. A new faction starts as a copy of another. When you remove one, you say who gets its harbours.

## Check and Play

**Check** lists what would trip up the game or puzzle a player: harbours that face land, islands that overlap, and names that nothing answers to. Double-click on a line to go there. It can also have the game read the world and all its missions. **Play** saves the world and starts a voyage in it.

## For programmers

| Module | Contents |
| --- | --- |
| `document.py` | The file: loading, saving and undoing |
| `chart.py` | Everything that can be pointed at on the chart, and every change that can be made to it. No windows |
| `outlines.py` | Shaping coasts |
| `renaming.py`, `factions.py` | Changes that reach into many sections |
| `catalogue.py` | What each part of the data is called, and which values it may have |
| `checks.py`, `new_world.py` | Finding mistakes, and worlds from nothing |
| `app.py` | The window. The panels and tools ask it for changes, and it brings all of them up to date |
| `map_view.py`, `tools.py` | The chart on the screen, and what the mouse does to it |
| `place_panel.py`, `data_pages.py`, `forms.py`, `dialogs.py`, `theme.py` | The rest of the window |

A new section in `world.mare` can be edited without any work here, because the forms are made from the data. To give it a proper name, a line of help and lists to choose from, add it to `catalogue.py`.
