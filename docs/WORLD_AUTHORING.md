# World and ship authoring

`world/<world_id>/world.mare` is the source of truth for authored world content and world-generation settings. It is a JSON document with the `MARE_ARCHIPELAGO` format identifier. The `objects` section contains the geographic layout, port definitions, faction assignments, per-port services and ship stock, world-start settings, trade goods and faction economies, traffic roles and spawn pools, settlement styles, harbour dimensions, reefs, wrecks, treasure, regional chart labels, faction visuals, economy balance and generation settings.

Each existing port has an entry in `PORT_SERVICE_DATA`. Its `services` object lists the available services, `prosperity` sets its local prosperity, `ship_stock` lists its shipyard stock, and `outfitter_categories` lists the outfitter categories. `PORT_SERVICE_CONFIG` contains the data-driven rules used when a new port is generated or an existing port changes faction. Add new port content to the existing world objects rather than creating a parallel Python definition.

Every ship class is stored in its own file in `ships/`. The filename is the lowercase ship class name with spaces replaced by underscores, followed by `.mare`. Each file uses the `MARE_SHIP_CLASS` format and contains a `name` and a `stats` object. `SHIP_CLASS_ORDER` in `world/<world_id>/world.mare` lists the classes that must have a matching file. Ship pools, traffic roles, shipyard stock and mission references refer to those class names. Each ship class also defines `outfit_capacity` and `standard_outfit_space`; the latter is the space occupied by its stock configuration. Outfit capacity is the only general limit on repeatable refits. Physical limits such as the number of built gunports remain ship-class properties.

Outfit definitions are separate authored files in `outfits/`. `outfits/catalogue.mare` lists the outfit IDs, default ship customisation, fitting categories and the outfitter's navigation groups. Every listed ID has a matching `outfits/<id>.mare` file using the `MARE_OUTFIT` format. Each outfit defines its own `space`, price and fitting properties. Repeatable refits also define an `upgrade_key`, `base_price` and `price_step`. Larger structural additions, such as a cargo-hold extension, should consume substantially more space than lighter fittings such as rigging. The category and fitting definitions belong here, not in `world/<world_id>/world.mare`.

`PORT_SERVICE_DATA` may still specify `outfitter_categories` for each port. Those entries only determine which catalogue sections a particular port offers; they do not define outfit names, prices, properties or capacity costs.

Mission-specific fleet support belongs in the relevant `.mission` file. The `support_ship` directive takes a quoted display name and a quoted ship class, for example:

```text
    support_ship "HMS Resolute" "Brigantine"
```

Python contains the loaders, validation, simulation and procedural-generation algorithms. It should not contain authored port, faction, ship-class, settlement-style, map-layout or service catalogues. The loaders reject missing or unlisted ship classes and unsupported data formats so broken content is caught when the project starts or its data is validated.

## Independent worlds

Each playable world lives in its own directory under `world/`. A world directory must contain `world.mare` and a `missions/` directory containing that world's `.mission` files. World discovery is automatic. Set `WORLD_SETTINGS.WORLD_NAME` for its display name and `WORLD_SETTINGS.IS_DEFAULT_WORLD` to `true` for the default world. Ships, outfits and other shared assets remain in their project-level directories.

Voyage saves are stored in `saves/<world_id>/` and carry that world identifier in their save data. Saves created before world support are assigned to the default world when they are first listed.
