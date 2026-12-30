# Mission and world scripting

Mission logic is authored in `.mission` files. World definitions and default data remain in the world's `world.mare` file; Python supplies the generic runtime only. Scripted world changes are stored in the save, so a mission can create or alter the world at any point in a conversation and the result survives a save/load cycle.

## Where missions live

Mission files are read from every folder under `world/<id>/missions`, in path order. The Caribbean groups them by the part they play:

| Folder | What goes in it |
| --- | --- |
| `00_prologue` | The opening scene and the sailing lessons |
| `01_campaign` | The main story, numbered in the order it is played |
| `02_dead_harbours` | One short story for each dead harbour on the 1704 chart |
| `03_tales` | Side stories complete in themselves, one file each |
| `04_side_voyages` | Longer side stories, one folder each, numbered in order |
| `05_ambient`, `06_events` | Encounters and world events that start by themselves |
| `07_after` | What becomes of the harbours and the people once their own stories are over |

`to offer` starts a mission by itself when its conditions are met, usually as the ship docks. `to show` only lists it under Special Jobs in its harbour. The first mission of a side story uses `to show`, so that it waits to be found, and the ones after it use `to offer` with `has "Previous Title: done"`, so that the story carries straight on. An offer that the player puts off moves to the Special Jobs list. Main missions also ask again at the next landing.

Missions can be put into the middle of a story that people are already playing. When a saved voyage is loaded, whatever comes before a mission that is finished or under way counts as finished too, so nobody is sent back. Anything that a skipped mission would have changed in the world stays as it was, so a later mission that relies on such a change should make it again.

[story_bible.md](story_bible.md) says who knows what and when. Read it before changing the Caribbean's story.

The parser is strict. An unknown instruction or a jump to a missing label stops the world from loading, with the file and the reason. Two tools catch the rest:

```bash
python tools/check_missions.py              # ports, labels, flags, pictures and titles, in every world
python tools/playtest_missions.py caribbean # plays the story through with random choices
```

`playtest_missions.py` takes `--seed` to repeat a run and `--transcript FILE` to write out every line that was shown, which is the quickest way to proofread.

## Telling the player where to go

| Directive | Effect |
| --- | --- |
| `lead "..."` | The sentence shown when this mission is the next one available: in the log, on the slip at the bottom right, and when the mission before it ends. Name the harbour. |
| `illustration "harbour_dawn"` | A picture from `assets/dialogue/illustrations`, by file name without its extension. |
| `deadline_days 12` | Game days allowed. One day is 60 seconds of sailing at normal speed. |
| `enemy "The Kestrel" "Corvette" fleeing laden` | A named target for a battle. The class is optional, and so are the [attributes](#ship-attributes) after it. |
| `battlefield "the waters off Redoubt" 23178 10720` | Where the battle is, in the same units as `world.mare`. Every battle needs one. |
| `support_ship "Nancy" "Brig" aggressive` | A ship that sails with the player for this mission, with attributes if she needs any. |
| `log "text"` | Adds a line to the Voyage page. |
| `log "People" "Mara Bell" "text"` | Adds a note about somebody to the People page. |

In dialogue, `<ship>` becomes the name of the player's ship and `*asterisks*` set italics. An option can hold text and commands before it jumps elsewhere:

```text
choice
    `"Who are you?"`
        `She does not look up. "Busy," she says.`
        goto asked
    `Say nothing.`
        goto quiet
```

Conversations belong to a stage of the mission: `on offer`, `on accept`, `on depart`, which plays once, the first time the ship casts off, `on waypoint_1`, `on visit` at the destination and `on complete`. A battle can also have `on kill`, after each ship, and `on victory`, which takes its place after the last one. If the last ship was boarded and taken rather than sunk, `on capture` plays instead, when there is one. Missions that end at sea, such as `objective explore`, go straight to `on complete`.

## Ship attributes

Attributes say what a ship is like, and so what she does. Every ship has some. List them after the name and class, in any order:

```text
enemy "Bounty Bess" "Schooner" fighting fleeing bounty
enemy "The Long Shadow" "Frigate" aggressive stubborn veteran
support_ship "The Magpie" "Sloop" fleeing
```

| Attribute | What she does |
| --- | --- |
| `aggressive` | Goes looking for enemies. With none in sight she sails for the last place one was reported. |
| `fighting` | Fights whatever comes near, but doesn't go looking. |
| `fleeing` | Runs from danger. With `fighting` as well, she weighs up the other side: she fights if she thinks she can win and runs if she doesn't. |
| `hunting` | Comes after the player from up to 6,000 units away. |
| `guarding` | Stays round the place she started from and leaves alone anything further off. |
| `escort` | Keeps beside the first ship in her mission or fleet that isn't an escort. A friendly escort keeps beside the player. |
| `stubborn` | Never breaks off, however badly it's going. |
| `yielding` | Strikes her colours as soon as she's boarded, without a fight. |
| `veteran` | Shoots straighter, reloads faster and is harder to board. |
| `laden` | Carries three times the usual cargo, so she's worth more taken than sunk. |
| `bounty` | Has a gold piece over her on the screen and a ring on the chart. This only marks her: the reward is the mission's, or the event's `bounty=`. |

A ship whose attributes don't include `aggressive`, `fighting` or `fleeing` is given `fighting`. An `enemy` with no attributes at all is `aggressive hunting`. Some pairs contradict each other, such as `aggressive` and `fleeing`, and the checker refuses them.

Every enemy can be crippled, boarded and taken like any other ship, and taking her counts as dealing with her. Write the victory scene with that in mind, or add an `on capture` one.

Ships that no script has described take theirs from the `SHIP_ATTRIBUTES` table in `world.mare`. Each role has a list of `[weight, [attributes]]`, and one is drawn for each new ship. The roles are the ones in `TRAFFIC_ROLES`, and `pirate`, `wanted` for the job board's bounties, and `mission enemy`.

To add an attribute, name it in `tidebound/ship_attributes.py`, and give it something to do in `tidebound/mixins/conduct.py`, where captains make up their minds.

## Starting missions from conditions or events

A mission can start when an event occurs:

```text
mission "A New Harbour Compact"
    name "A New Harbour Compact"
    description "A charter is offered only to captains who reach a prosperous independent harbour."
    source "Port Royal"
    destination "Port Royal"
    reward 300
    start_on landing
    start_expression "event_faction == 'Independent' and event_prosperity >= 60 and 'trade' in event_services"
    on accept
        conversation
            `The harbourmaster lays a charter across the desk.`
            choice
                `I will hear the terms.`
                    accept
    on landing
        conversation
            `The port's independence and prosperity have drawn the attention of the charter council.`
```

`start_on` accepts one or more comma-separated event names. `start_event` is an alias. Event names are case-insensitive; spaces and hyphens are normalised to underscores, and common aliases are accepted (`port_landing` becomes `landing`, `ship_destroyed` becomes `destroyed`, and `player_disabled` becomes `disabled`).

`start_expression` is checked when a declared start event occurs. It can also be used by itself, without `start_on`, in which case the expression is checked continuously while no other mission or conversation is active. This is useful for thresholds and proximity requirements:

```text
start_expression "combat_rating >= 12 and escorts >= 3 and ship_class == 'Frigate'"
```

The expression language supports boolean `and`, `or`, `not`, comparisons, arithmetic and named functions. Available context includes:

- Player state: `gold`, `world_time`, `at_sea`, `docked`, `docked_port`, `region`, `ship_class`, `hull`, `hull_percent`, `speed`, `wind_strength`, `sail_setting`, `escorts`, `fleet`, `fleet_power`, `combat_rating`, `combat_kills`, `disabled`, `boarding`, and `boarding_target`.
- Current port: `current_port_faction`, `current_port_prosperity`, `current_port_services`, and `current_port_shipyards`.
- Trigger payload: `event_name`, `event_entity`, `event_entity_kind`, `event_entity_id`, `event_port`, `event_faction`, `event_previous_faction`, `event_ship_class`, `event_prosperity`, `event_hull_percent`, `event_services`, `event_shipyards`, `event_by_player`, `event_cause`, `event_attacker`, `event_attacker_faction`, `event_x`, `event_y`, `event_amount`, `event_combat_rating`, and `event_previous_combat_rating`.
- Functions: `port_faction(name)`, `port_prosperity(name)`, `port_has_service(service[, port])`, `port_has_shipyard(yard[, port])`, `shipyard_has_class(yard, ship_class)`, `distance_to_entity(kind, name)`, `entity_exists(kind, name)`, `escort_count()`, `has_ship_class(ship_class)`, `faction_standing(faction)`, `standing(faction)`, `flag(key)`, `variable(key[, scope])`, `var(key[, scope])`, `visited(port)`, `visits(port)`, `mission(id)`, `has_mission(id)`, `near_port(port)`, `distance_to_port(port)`, `near_island(name)`, `island_known(name)`, `near_wreck(name)`, `wreck_known(name)`, `ships_nearby([radius])`, `cargo(good)`, `upgrade(name)`, and `since_mission(id)`.

For example, a mission can begin when the player comes within 900 chart units of a named island and has at least two escorts:

```text
start_expression "distance_to_entity('island', 'Whisper Cay') <= 900 and escort_count() >= 2"
```

`distance_to_entity(kind, name)` has meaningful positions for `port`, named `island`, `reef`, `wreck`, `ship`, `fleet`, and generic entities that define both `x` and `y`. A fleet uses the average position of its surviving member ships; factions, ship classes and shipyards have no map position. `entity_exists(kind, name)` can also test `fleet`, `faction`, `ship_class`, and `shipyard`. An unknown or non-positional entity is treated as very far away by `distance_to_entity`.

## Event sections

A mission can react to world events while active by defining sections such as:

```text
on landing
    conversation
        `You have made landfall.`
on disabled
    log "The flagship has been disabled."
on boarding
    log "A boarding action has begun."
on boarding_captured
    log "A vessel has been captured."
on destroyed
    log "A ship has gone down."
on combat_rating_changed
    log "Your combat reputation has changed."
on port_faction_changed
    log "A harbour has changed hands."
on port_services_changed
    log "The harbour's facilities have changed."
on ship_faction_changed
    log "A vessel has changed allegiance."
on entity_created
    log "A scripted world entity has been created."
on entity_modified
    log "A scripted world entity has been altered."
on entity_deleted
    log "A world entity has been removed."
```

The runtime also emits kind-specific entity events such as `port_created`, `island_created`, `ship_created`, `wreck_deleted`, and `shipyard_deleted`. Ship disablement, boarding and destruction events include the affected vessel's name, faction and class where available. Destruction events include whether the player caused the sinking and the cause recorded by the game. Combat-rating events include the previous and new rating and the amount awarded.

Available lifecycle events include `landing`, `disabled`, `boarding`, `boarding_captured`, `destroyed`, `combat_rating_changed`, `port_faction_changed`, `port_services_changed`, `ship_faction_changed`, `entity_created`, `entity_modified`, `entity_deleted`, and the kind-specific created/deleted events. Active mission event sections work even if the event is not listed in `start_on`.

## Dynamic world commands

The following commands work in dialogue actions, choice actions, and ambient mission-event actions. JSON properties are passed as a single-quoted JSON object so the mission parser keeps the entire object together.

### Create entities

```text
create_entity island "Whisper Cay" '{"x": 17000, "y": 11000, "radius": 420, "revealed": true}'
create_entity reef "Black Teeth" '{"x": 18000, "y": 10500, "radius": 170}'
create_entity wreck "Lost Meridian" '{"x": 17700, "y": 11200, "surface_gold": 100}'
create_entity faction "Salt League" '{"colour": [80, 120, 150], "initial_relation": 10, "produces": ["rum"], "wants": ["timber"]}'
create_entity ship_class "Sable Frigate" '{"stats": {"hull": 180, "guns": 24, "length": 130, "beam": 35}}'
create_entity shipyard "salt_yard" '{"name": "Salt League Yards", "description": "A private naval yard.", "ship_classes": ["Sloop", "Sable Frigate"]}'
create_entity port "Whisper Haven" '{"x": 17000, "y": 11000, "faction": "Salt League", "prosperity": 65, "services": {"job_board": true, "trade": true, "shipyard": true}, "shipyards": ["salt_yard"]}'
create_entity ship "The Red Osprey" '{"ship_type": "Brig", "attitude": "hostile", "x": 18000, "y": 12000, "faction": "Salt League"}'
create_entity ship "League Tender" '{"ship_type": "Sloop", "attitude": "neutral", "x": 18100, "y": 12100, "faction": "Salt League"}'
create_entity ship "League Escort" '{"ship_type": "Sloop", "attitude": "escort", "x": 18200, "y": 12200, "faction": "Salt League"}'
create_entity fleet "Salt League Squadron" '{"attitude": "friendly", "ships": [{"name": "League Scout", "ship_type": "Sloop", "x": 18300, "y": 12300}, {"name": "League Guard", "ship_type": "Brig", "x": 18400, "y": 12400}]}'
```

A new island or reef accepts either a polygon (at least three `[x, y]` points) or an `x`, `y`, and radius/size. A ship requires a known `ship_type`. It can have `attributes`, as a list. Ship attitudes are `hostile`, `neutral`, `friendly`, and `escort` (also `player`/`fleet` for ships added to the player's fleet). A fleet accepts a `ships` array; each entry supplies the same ship properties as `create_entity ship`, and the fleet's `attitude` is used as the default for its ships.

A new ship class inherits unspecified characteristics from the default ship class; provide the changed values under `stats`. Optional `groups` and `spawn_pools` arrays place the class into existing hull categories and random fleet-generation pools. When omitted, the class inherits the default ship class's memberships. For example:

```text
create_entity ship_class "Sable Frigate" '{"stats": {"hull": 180, "max_cannons": 48, "length": 130, "beam": 35, "cargo": 45, "collision_radius": 58}, "groups": [], "spawn_pools": ["mission_enemy"]}'
```

A shipyard uses a stable ID as its entity ID. To make that yard available at a port, include its ID in the port's `shipyards` list and enable the port's `shipyard` service. New factions can set `naval_factions`, `trade_factions`, `civilian_factions`, and `contraband_restricted_factions`, alongside `produces`, `wants`, `colour`, and `initial_relation`.

### Modify, move and remove entities

```text
modify_entity port "Port Royal" faction "Salt League"
modify_entity port "Port Royal" prosperity 70
modify_entity port "Port Royal" services.trade true
modify_entity ship "The Red Osprey" hull 24
modify_entity wreck "Lost Meridian" discovered true
modify_entity shipyard "salt_yard" description "The League's expanded naval yard."
modify_entity shipyard "salt_yard" ship_classes '["Sloop", "Brig", "Sable Frigate"]'
move_entity port "Port Royal" 12345 6789
move_entity island "Whisper Cay" 17500 11400
move_entity reef "Black Teeth" 18100 10600
move_entity wreck "Lost Meridian" 17900 11300
move_entity ship "The Red Osprey" 18500 12500
move_entity fleet "Salt League Squadron" 19000 13000
delete_entity wreck "Lost Meridian"
delete_entity ship "The Red Osprey"
delete_entity fleet "Salt League Squadron"
delete_entity shipyard "salt_yard"
```

`modify_entity` accepts direct properties and dotted properties such as `services.trade` or `stats.hull`. Nested objects can be supplied as JSON. Ship-class changes update the active class catalogue and its derived cargo/collision values; changing `groups` or `spawn_pools` updates those memberships. `move_entity` supports ports, islands, reefs, wrecks, ships, fleets and generic map entities. Moving a fleet translates all its member ships together. `distance_to_entity` resolves a fleet to the average position of its surviving member ships. Removing the only remaining port or the port where the player is currently docked is refused. A ship class in active use cannot be deleted, and a faction currently used by a port or ship cannot be deleted.

Entity-kind aliases include `harbour`, `harbor`, and `settlement` for `port`; `shipwreck` for `wreck`; `vessel` for `ship`; `class` for `ship_class`; `yard` for `shipyard`; `shoal` for `reef`; and `isle` for `island`.

### The talk on the quay

A harbour's news is a property like any other, so the talk can keep up with the story. It is kept in the save, and lasts until something else is said:

```text
modify_entity port "Port Royal" news "Five of Vane's ships are at the bottom of the Windward Passage. People are leaving their doors unlocked again."
```

Some harbours start with news that points to a side story. Leave those alone, or put the hint into the new words.

### Whose ships are about

`traffic_share` changes the mixture of flags among the ships that sail about by themselves. It takes a role from `TRAFFIC_ROLES`, a faction and a weight. The weights start out as the world's `TRAFFIC_FACTION_WEIGHTS`, and only matter next to each other:

```text
traffic_share "naval patrol" "Independent" 35
traffic_share "merchant" "Meridian Company" 40
```

Ships already at sea are left as they are. The mixture shifts as new ones set out.

### The crew

```text
crew_morale 5
add_crew 1
```

`crew_morale` raises the spirits of the flagship's crew, or lowers them if it's negative. `add_crew` takes people on, as far as there is room for them.

### Beaches

What a captain finds after landing a boat comes from the `LANDFALLS` list in `world.mare`. Each entry has some `text`, and either `options` or something to `do` straight away. An option has its own `text`, a `reply` and something to `do`. The things to do are any of the commands on this page.

```json
{
  "text": ["There's a goat on the beach. It's wearing a hat."],
  "options": [
    {"text": "Take the hat.", "reply": ["There are some coins sewn into the lining."], "do": ["give_gold 12"]},
    {"text": "Salute.", "reply": ["Two of the crew say that it saluted back."], "do": ["crew_morale 5"]}
  ]
}
```

### Port services and shipyard inventories

Port service keys come from the world's `PORT_SERVICE_CONFIG.PORT_SERVICE_KEYS`: `trade`, `job_board`, `special_jobs`, `shipyard`, `outfitter`, `repairs`, `harbour_news`, `fleet`, and `diplomacy`.

```text
add_port_service "Port Royal" trade
remove_port_service "Port Royal" job_board
add_shipyard_ship salt_yard "Sable Frigate"
remove_shipyard_ship salt_yard "Sloop"
```

The service helpers accept a port name and service ID. Shipyard inventory helpers accept a shipyard ID and ship class name.

## Variables, delayed actions and emitted events

Script variables persist in the save and are available to expressions through `variable(key[, scope])` or `var(key[, scope])`. Scopes are `world`, `mission`, `faction`, and `port`:

```text
set_variable world rumour_seen true
set_variable mission trust 3
add_variable faction reputation 1
remove_variable port temporary_lease
```

Faction and port scoped values are keyed to the faction or current port context when written/read.

`schedule_action` runs another supported command after a number of in-game seconds. `emit_event` dispatches a mission trigger with an optional JSON payload:

```text
schedule_action 30 modify_entity port "Port Royal" prosperity 70
emit_event convoy_arrived '{"name": "Salt League convoy", "faction": "Salt League"}'
```

Events raised while a conversation is open are queued and processed after it closes, provided a mission is listening for them. If another mission is active and has no section for an event, an available mission that listens for that event is queued until the current mission ends. The queue and delayed actions are saved.

## Using commands in dialogue choices

World changes can depend directly on the player's choice. Any of the commands in this guide can be placed under a dialogue choice:

```text
on offer
    conversation
        `The council offers to establish a harbour for your allies, but only if you provide a safe anchorage.`
        choice
            `Establish Whisper Haven and grant the League a yard.`
                create_entity shipyard "salt_yard" '{"name": "Salt League Yards", "ship_classes": ["Sloop", "Brig"]}'
                create_entity port "Whisper Haven" '{"x": 17000, "y": 11000, "faction": "Salt League", "prosperity": 65, "services": {"trade": true, "job_board": true, "shipyard": true}, "shipyards": ["salt_yard"]}'
                set_variable world league_charter_signed true
                emit_event harbour_chartered '{"port": "Whisper Haven", "faction": "Salt League"}'
                close
            `Refuse the charter.`
                set_variable world league_charter_refused true
                close
```

This means the same mission can create different ports, factions, fleets or trade arrangements depending on what the player chooses, and later missions can test the saved variables or listen for the emitted event.

## Ambient mission events

The ambient event format also supports the expanded condition and action types. Existing logical groups (`all`, `any`, `not`) and comparisons can be combined with conditions for current-port faction/prosperity/service/shipyard, script variables, combat rating/kills, disabled state and boarding state. New actions use the same entity, variable, scheduling and event commands, represented in the event JSON as `create_entity`, `modify_entity`, `delete_entity`, `move_entity`, `add_port_service`, `remove_port_service`, `add_shipyard_ship`, `remove_shipyard_ship`, `set_variable`, `add_variable`, `remove_variable`, `schedule_action`, and `emit_event`.

`spawn_fleet` takes attributes among its ship classes, and they apply to the whole fleet:

```text
event_action spawn_fleet "The False Light" "Captain Jem Skerritt" 2 3 4 0.42 820 "Schooner" "Sloop" aggressive bounty attitude=hostile bounty=35
```

The full expression language available to mission `start_expression` is broader than the ambient-event expression parser. Ambient event trigger expressions support the event variables and named one-argument functions listed by the event parser; use mission `start_expression` for compound distance-to-entity checks or multi-argument world queries.
