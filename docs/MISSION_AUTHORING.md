# Mission authoring

Missions are human-readable `.mission` files in `world/<world_id>/missions/`. Existing mission files remain valid. The additions below are optional.

## Offer locations and any-harbour contracts

A normal port contract uses a named source:

```text
source "Port Royal"
offer_at "port"
```

To offer the same contract at every harbour, use either an empty source or an any-harbour source:

```text
source "any port"
offer_at "port"
```

```text
offer_at "any_port"
```

`any_harbour` and `any_harbor` are accepted aliases. On acceptance, the harbour where the captain actually accepts the contract is stored as the voyage origin. Route distance, chart route, ordered port calls and completion diplomacy use that real harbour. The accepted origin is saved with the voyage.

Other offer locations:

| `offer_at` | When the offer can appear |
| --- | --- |
| `port` | While docked at the named `source` port |
| `any_port` | At any harbour |
| `sea` | While sailing |
| `anywhere` | At sea or in harbour |
| `near:Port Royal` | Within 1,500 chart units of that port |
| `at:Port Royal` | While docked at that specific port |
| `near_ship` | Within 650 units of a living traffic or pirate ship |
| `near_wreck` | Within 700 units of an unsalvaged wreck |
| `region:Old Caribbean` | In the named region |

Non-port offers are presented as ambient encounters. They can also use `priority`, `repeatable`, `cooldown`, and `max_triggers`.

## Mission conditions and variables

Mission conditions are real expressions. Variables set with `set` are stored in the voyage's world flags and can be read later with `flag()`, `variable()`, or `var()`.

```text
on accept
    set "captain_paid" 1
    set "crew_trust" 25
```

A later section can test those values:

```text
on visit
    branch paid
        expression flag("captain_paid") >= 1
    `You kept your word and paid the captain.`
    goto continue
    label paid
        `The captain remembers that you paid in advance.`
    label continue
        close
```

You can also use expressions directly in mission headers:

```text
offer_expression "flag('crew_trust') >= 20 and gold >= 100"
show_expression "not flag('contract_hidden')"
accept_expression "hull_percent >= 35 and fleet >= 1"
start_expression "flag('rescue_authorised') == true"
fail_expression "flag('witness_lost') == true"
complete_expression "flag('cargo_delivered') == true"
```

`start_expression` automatically accepts an available mission when its expression becomes true and no other mission is active. `offer_expression` controls eligibility. `show_expression` and `display_expression` hide a posting. `accept_expression` is checked again when the player accepts. `fail_expression` and `complete_expression` are monitored while the mission is active.

Available values include `gold`, `time`, `world_time`, `at_sea`, `docked`, `docked_port`, `region`, `ship_class`, `hull`, `hull_percent`, `wind_strength`, `wind_angle`, `sail_setting`, `sail_percent`, `oars_deployed`, `speed`, `player_speed`, `fleet`, `escorts`, `fleet_power`, `jobs`, `relics`, `unique_items`, `cargo_load`, `cargo_free_space`, and `nearby_ships`.

Useful functions include:

- `flag("key")`, `variable("key")`, `var("key")`, `has_flag("key")`
- `mission("Mission title")`, `has_mission("Mission title")`, `since_mission("Mission title")`
- `event("event_id")`
- `standing("Faction")`, `upgrade("cannons")`
- `cargo("good_id")`
- `visited("Port")`, `visits("Port")`, `port_faction("Port")`
- `near_port("Port", radius)`, `distance_to_port("Port")`
- `near_island("Island")`, `island_known("Island")`
- `near_wreck("Wreck")`, `wreck_known("Wreck")`
- `ships_nearby(radius, "Faction")`

Conditions accept `and`, `or`, `not`, comparisons (`==`, `!=`, `>`, `>=`, `<`, `<=`, `in`, `not in`) and arithmetic.

## Deadlines

`deadline` is measured in simulation seconds and begins when the mission is accepted. The more readable alternatives convert to seconds:

```text
deadline_minutes 45
deadline_hours 3
deadline_days 2
```

When the timer expires, the mission fails and its `timeup` conversation section is used if present; otherwise the normal `fail` section is used. The remaining time is saved and restored.

## Mission actions and rewards

Actions can be placed in any conversation section or choice. Examples:

```text
on complete
    reward 500
    add_cargo "fish" 8
    repair_ship 35
    grant_item "Captain's Signet" "A silver signet presented for your service."
    grant_upgrade "hull" 1
    adjust_relation "Free Captains" 5
```

Supported additional actions include `give_gold`, `set_gold`, `set_flag`, `add_flag`, `remove_flag`, `set_mission_state`, `schedule_event`, `enable_event`, `disable_event`, `retreat_fleet`, `reveal_island`, `reveal_wreck`, `spawn_island`, `set_port_faction`, `set_wind`, and `set_sea_state`.

`repair_ship` restores the specified number of hull points, up to the flagship's maximum. `grant_item` adds a keepsake to the unique-item and relic collections. `grant_upgrade` increases one of `cannons`, `hull`, `rigging`, or `rudder`. Crew is managed separately at ports. `add_cargo` and `remove_cargo` use the good's ID and respect hold capacity and available stock.

## Spawned fleets

A conversation or mission event can spawn a fleet with this syntax:

```text
on accept
    spawn_fleet "The Governor's Guard" "Commodore Vale" 2 4 8 0.85 1250 Brigantine Brig Schooner attitude=friendly faction=Crown behavior=escort temporary=900
```

The seven required values are fleet name, commander, minimum ships, preferred maximum, hard maximum, strength ratio against the player's fleet, and spawn distance. Ship types follow those values. Optional `key=value` attributes:

| Attribute | Values and effect |
| --- | --- |
| `attitude` | `hostile`, `friendly`, or `neutral` toward the player |
| `faction` | Faction identity used by the fleet and its commander |
| `behavior` | `standard`, `aggressive`, `cowardly`, `escort`, or `bounty` |
| `target` | A ship name, faction, fleet ID, `enemy`, or `hostile` target selector |
| `temporary` | Number of simulation seconds before the fleet withdraws |
| `escort` | Alias for `temporary` |
| `bounty` | Gold paid to the player for each ship personally sunk |
| `aggressive` | `true` makes the fleet seek opposing mission fleets |
| `cowardly` | `true` makes the fleet withdraw when its hull falls below 48% |

Friendly temporary fleets using `behavior=escort` sail in company with the flagship and engage opposing mission fleets. Temporary mission escorts withdraw when their timer expires or the owning mission ends. Hostile fleets remain hostile to the player. Fleet behaviour and timers are saved with the voyage.

The same `spawn_fleet` action can be used in `event_action` lines or in an `event_spawn_fleet` declaration. For event fleets, the event's `event_faction` and `event_attitude` values are used when the spawn declaration does not override them.

## Example: variables, a timed any-harbour job and an escort

```text
mission "A Message for the Islands"
    category "side"
    source "any port"
    destination "San Aurelio"
    offer_at "port"
    deadline_days 2
    reward 0
    offer_expression "gold >= 20 and not flag('message_delivered')"
    on accept
        set "message_taken" true
        give_gold -20
        spawn_fleet "The Courier's Guard" "Captain Elian" 1 2 4 0.45 1000 Schooner attitude=friendly faction=Independent behavior=escort temporary=7200
        `The courier guard will accompany you for the passage. Make for San Aurelio before the deadline.`
        close
    on complete
        set "message_delivered" true
        reward 180
        `The message is delivered.`
        close
    on timeup
        set "message_lost" true
        `The deadline has passed. The recipient has already sailed.`
        close
```

For an offer that should be an automatic encounter at sea, use `offer_at "sea"` and give it an `on offer` section. For an automatically launched mission, use `start_expression` instead.


### Player salaries

Mission dialogue actions can establish or adjust named monthly salaries. A salary is paid automatically when the in-game calendar advances into a new month, and named entries remain available for later adjustment.

```
set_salary "Free Council" 100
adjust_salary "Free Council" -10
set_salary "Free Council" 90
```

`set_salary` replaces the named amount. `adjust_salary` adds to or subtracts from the existing amount. Positive values are paid to the player; negative values are recurring payments made by the player to the named person or organisation. Multiple arrangements are processed once per in-game month. If the player cannot cover a negative salary, the unpaid amount is recorded as debt and remains due in later months, even if the arrangement is subsequently changed or stopped.

Each world has its own mission namespace and progression state. Place a mission only in the `missions/` directory inside the world whose geography and flags it references. The game discovers world folders automatically.
