# World and ship authoring

`world/world.mare` is the source of truth for authored world content and world-generation settings. It is a JSON document with the `MARE_ARCHIPELAGO` format identifier. The `objects` section contains the geographic layout, port definitions, faction assignments, per-port services and ship stock, world-start settings, trade goods and faction economies, traffic roles and spawn pools, settlement styles, harbour dimensions, reefs, wrecks, treasure, regional chart labels, faction visuals, economy balance and generation settings.

Each existing port has an entry in `PORT_SERVICE_DATA`. Its `services` object lists the available services, `prosperity` sets its local prosperity, `ship_stock` lists its shipyard stock, and `outfitter_categories` lists the outfitter categories. `PORT_SERVICE_CONFIG` contains the data-driven rules used when a new port is generated or an existing port changes faction. Add new port content to the existing world objects rather than creating a parallel Python definition.

Every ship class is stored in its own file in `ships/`. The filename is the lowercase ship class name with spaces replaced by underscores, followed by `.mare`. Each file uses the `MARE_SHIP_CLASS` format and contains a `name` and a `stats` object. `SHIP_CLASS_ORDER` in `world/world.mare` lists the classes that must have a matching file. Ship pools, traffic roles, shipyard stock and mission references refer to those class names.

Mission-specific fleet support belongs in the relevant `.mission` file. The `support_ship` directive takes a quoted display name and a quoted ship class, for example:

```text
    support_ship "HMS Resolute" "Brigantine"
```

Python contains the loaders, validation, simulation and procedural-generation algorithms. It should not contain authored port, faction, ship-class, settlement-style, map-layout or service catalogues. The loaders reject missing or unlisted ship classes and unsupported data formats so broken content is caught when the project starts or its data is validated.
