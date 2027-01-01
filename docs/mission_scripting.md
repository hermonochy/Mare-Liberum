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

`to offer` and `to show` both say when a mission may be offered, and if it has both, both have to be true. Nothing is listed anywhere. When the ship docks, one of the missions that could be offered there speaks up, and the others wait for another docking. The main story goes first, then whatever has waited longest, and then by priority. Whoever spoke up at the last docking lets somebody else go first. An offer that the player puts off goes to the back of the queue and comes round again. Use `has "Previous Title: done"` to make a story follow on.

Missions can be put into the middle of a story that people are already playing. When a saved voyage is loaded, whatever comes before a mission that is finished or under way counts as finished too, so nobody is sent back. Anything that a skipped mission would have changed in the world stays as it was, so a later mission that relies on such a change should make it again.

The Isles of Ember and the Mirror Tide are laid out in the same way, without the dead harbours. [One story bible](story_bible_isles_of_ember.md) says who knows what and when in the first, and [another](story_bible_mirror_tide.md) in the second. Read it before changing the story.

The parser is strict. An unknown instruction or a jump to a missing label stops the world from loading, with the file and the reason. Two tools catch the rest:

```bash
python tools/check_missions.py              # ports, labels, flags, pictures and titles, in every world
python tools/playtest_missions.py caribbean # plays the story through with random choices
```

`playtest_missions.py` takes `--seed` to repeat a run and `--transcript FILE` to write out every line that was shown, which is the quickest way to proofread.

## A whole mission

```text
mission "The Slow Ships"
    category "side"
    description "See two merchantmen from Port Royal to Havana, and call at the cay on the way."
    source "Port Royal"
    destination "Havana"
    reward 260
    deadline auto
    ship "Patience" "Merchantman" friendly fleeing leisurely to "Havana"
    ship "Prudence" "Brig" friendly fleeing to "Havana"
    objective arrive "Patience" "Prudence" 1 says "See at least one of them into Havana"
    objective optional land "Driftwood Cay" says "Look for the cooper on Driftwood Cay"
    on offer
        conversation
            `"<captain>," says the clerk, "we have two ships and no guns. You have <days_allowed> days, and there is <reward> gold in it."`
            choice
                `"Done."`
                    accept
                `"Not today."`
                    defer
    on ashore "Driftwood Cay" once
        conversation
            `The cooper is sitting on his toolbox. He has been expecting somebody called <player_name> for a week.`
        set found_the_cooper true
    on ship_lost
        conversation
            `<event_ship> is gone. There will be a letter to write.`
    on when "ship_distance('Patience') > 4000" once
        conversation
            `Patience has dropped a long way astern. She is firing a gun to remind you about it.`
    on visit
        conversation
            `They come in one after the other, as if it had been easy.`
```

## Several missions at once

A captain can have any number of missions in hand. Two rules keep them apart:

- A harbour offers one mission for each docking, and no more. Whatever else is waiting there is offered at later dockings. Missions that begin at sea are not limited.
- The sailing lessons are taken one at a time, before anything else.

Each mission keeps its own progress, ships, deadline and `mission` variables. Scenes wait for each other, so two missions can react to the same event. Put `exclusive` in a mission that can't share the captain with any other.

Write scenes with this in mind. The ship may have come from anywhere, and the player may have been doing something else for a week.

## Telling the player where to go

| Directive | Effect |
| --- | --- |
| `lead "..."` | The sentence shown when this mission is the next one available: in the log, on the slip at the bottom right, and when the mission before it ends. Name the harbour. |
| `illustration "harbour_dawn"` | A picture from `assets/dialogue/illustrations`, by file name without its extension. |
| `battlefield "the waters off Redoubt" 23178 10720` | Where the battle is, in the same units as `world.mare`. Every battle needs one. |
| `log "text"` | Adds a line to the Voyage page. |
| `log "People" "Mara Bell" "text"` | Adds a note about somebody to the People page. |

`*Asterisks*` set italics. An option can hold text and commands before it jumps elsewhere:

```text
choice
    `"Who are you?"`
        `She does not look up. "Busy," she says.`
        goto asked
    `Say nothing.`
        goto quiet
```

### Pay and time

| Directive | Effect |
| --- | --- |
| `reward 300` | 300 gold. The price of every mission is written in its file. Leave it out, or write 0, when there is no pay. |
| `reward auto` | Works the pay out from the distance, the danger and the hurry. `reward auto 1.5` pays half as much again. Add `cargo_tons 20` or `risk 2` to have them counted. The worlds that come with the game don't use it. |
| `passengers 3` | People to be carried, for `<passengers>`. |
| `deadline auto` | Time for the whole voyage three times over, and a week besides, with more for every battle and task. It leaves room for weather, delays and a detour or two. |
| `deadline express` | Enough time, and none to spare. |
| `deadline_days 12` | Exactly 12 days. One day is 60 seconds of sailing at normal speed. |
| `deadline none` | It can wait for ever. So can any mission that doesn't mention a deadline. |

The clock only runs at sea. The player is told when there are five days left, and again at the end. When the time runs out, `on timeup` plays, or `on fail` if there isn't one. Main missions can then be taken on again, and others can't.

The sums for deadlines are in `tidebound/contracts.py`. So are the prices on the job board, which are worked out from the distance, the load, the danger and the hurry. A world can change any of them with a `CONTRACT_RATES` table in `world.mare`. To see what every mission pays and how long it allows:

```bash
python tools/price_missions.py caribbean
```

## Objectives

A mission can ask for any number of things, one `objective` to a line:

```text
objective [optional] <kind> ["target" ...] [how many] [x y] [says "what to tell the player"]
```

They can be done in any order, unless the mission says `ordered`. When all of them are done, `on objectives_done` plays. A battle, or a mission with an `on visit` scene, then sends the player to the `destination`. Any other ends there and then. `on objective_2` plays when the second one is done. An `optional` one never holds anything up.

| Kind | What has to be done |
| --- | --- |
| `kills 2` | Deal with the mission's own enemies. |
| `destroy "Name"`, `capture`, `board`, `disable` | Sink, take, board or cripple that ship. Without a name, any ship will do, and a number asks for several. |
| `hail "Name"`, `repair "Name"` | Talk to a ship, or see her mended, in a yard or at sea. |
| `arrive "Name" "Name" 1` | See ships safely in. The number is how many have to get there, and the mission fails if too few are left. |
| `escape` | Shake off everybody who is giving chase. |
| `race` | Be home before every `racer`. Coming second fails the mission. |
| `land "Island"` | Run a boat up its beach. |
| `explore "Island"`, `discover "Island"`, `reach "the wreck buoy" 5200 3100` | Close with an island, sight it, or get to a place at sea. |
| `rescue "the Baxters" 2 5200 3100` | Pick up two people at that place, with **R**. Without a place, it counts anybody rescued by any means. |
| `salvage "wreck"`, `discover_wreck "wreck"`, `treasure "relic"` | Work a wreck, find one, or dig something up. |
| `visit_port "Havana"` | Put in there. `waypoint` does the same thing in a fixed order, with a scene for each. |
| `gold 5000`, `crew 40`, `ships 3`, `combat_rating 20` | Have that much. |
| `own_ship "Frigate"`, `outfit "Lateen Cut"`, `cargo "rum" 20` | Own it, have it fitted, or carry it. |
| `standing "Merchant League" 30` | Be that well thought of. |
| `jobs 3`, `buy "sugar" 10`, `sell "rum" 10` | Do that much business, counted from when the mission began. |
| `event crew_hired 5` | Any [event](#scenes-and-events) at all, that many times. |
| `when "ships >= 2 and gold > 900"` | Any [condition](#starting-missions-from-conditions-or-events) at all. |

## Ships in a mission

| Directive | Who she is |
| --- | --- |
| `enemy "The Kestrel" "Corvette" fleeing laden` | A target, waiting at the battlefield. The class is optional. |
| `support_ship "Nancy" "Brig" aggressive` | Sails with the player, in the line with the other escorts. |
| `ship "Patience" "Merchantman" friendly fleeing` | Goes about her own business. She can be `friendly`, `neutral` or `hostile`. |
| `racer "Percival's Pride" "Brigantine" urgent` | A rival in a race. |

`enemy_faction "Orme and Orme"` says whose ships the enemies are. Without it they belong to the pirates.

[Attributes](#ship-attributes) come after the class. Any of these ships can be given somewhere to go, either on the same line or on one of its own. She calls at each place in turn, and stays at the last:

```text
ship "Patience" "Merchantman" friendly leisurely to "Tortuga" "Havana"
course "Nancy" "Tortuga" 6000 4200 "Port Royal"
```

Places are harbours by name, or an x and a y in the units of `world.mare`. `urgent` ships make all the sail they can and don't stop to fight. `leisurely` ones carry about a third of it. Every ship sails by the same rules as the player's, so how fast she goes depends on her class, her hands and the wind. A ship with somewhere to go finds her own way round whatever is between, and doesn't wait for the player.

Racers with no course of their own take the mission's waypoints and destination. They sail a little harder when the player is ahead and a little easier when he is a long way behind, so a race stays a race. The HUD shows the player's place. `on race_won` or `on race_lost` plays at the finish.

When the mission is over, the ships that are left finish their voyages and go back to ordinary life.

## Scenes and events

A scene is a section that starts with `on`. The ones that belong to the mission's own progress are:

| Scene | When it plays |
| --- | --- |
| `offer` | When the mission is offered. |
| `accept` | When it has been taken on. |
| `decline` | When it is refused. |
| `defer` | When it is put off. |
| `depart` | When you leave harbour after taking it on. |
| `leave` | When another word for depart. |
| `enter` | When you come into any harbour, before anything else. |
| `waypoint` | When you call at any waypoint. |
| `stopover` | When another word for waypoint. |
| `visit` | When you reach the destination with everything done. |
| `complete` | When it is being paid for. |
| `fail` | When it has been failed. |
| `timeup` | When it has been failed because the time ran out. |
| `abort` | When you gave it up. |
| `kill` | When one of its enemies is beaten. |
| `capture` | When the last of its enemies is taken. |
| `victory` | When the last of its enemies is beaten. |
| `objectives_done` | When everything asked for is done. |
| `ship_lost` | When a ship you were to see safely in is lost. |
| `race_won` | When you came home first. |
| `race_lost` | When somebody beat you. |

`on waypoint_1`, `on waypoint_2` and so on play at each call, and `on objective_1` and so on as each objective is done. If the last enemy was taken rather than sunk, `on capture` plays instead of `on victory`, when there is one. Missions that end at sea, such as `objective explore`, go straight to `on complete`.

Any other scene waits for an event, for as long as the mission is in hand:

```text
on destroyed
on hailed "The Gull"
on ashore "Driftwood Cay" once
on when "hull_percent < 40" once
```

A name in quotes means that it has to be about that ship, island, port, good or fitting. `once` means that it only plays the first time. `on when` watches a condition, and always plays only once.

| Event | What has happened | What it says about itself |
| --- | --- | --- |
| `landing` | You make fast in a harbour. | Port, faction, prosperity, services, shipyards. |
| `departed` | You cast off. | Port, faction. |
| `ashore` | A boat is run up a beach. | Name and island, boat, first (whether it is the first time). |
| `boat_lowered` | You take to the ship's boat. | Name (the boat), ship. |
| `boat_recovered` | The boat is hoisted in again. | Name (the boat), ship. |
| `island_discovered` | An island comes into sight for the first time. | Name, island. |
| `treasure_found` | A chest is dug up. | Name, island, amount. |
| `wreck_found` | A wreck is found. | Name, x, y. |
| `wreck_salvaged` | Something is raised from a wreck. | Name, amount. |
| `reef_struck` | The flagship touches bottom. | Name (the reef), hull_percent. |
| `disabled` | A ship is crippled. | Name, ship_class, faction, by_player, flagship. |
| `destroyed` | A ship is sunk. | Name, ship_class, faction, cause, by_player, x, y. |
| `repaired` | A ship is mended, at sea or in a yard. | Name, helper, flagship, where. |
| `boarding` | A boarding fight begins. | Name, ship_class, faction, attacker, by_player. |
| `boarding_captured` | A ship is taken. | Name, ship_class, faction, by_player. |
| `boarding_repelled` | Your boarders are driven off, or called back. | Name, ship_class. |
| `under_attack` | You are hit, after a quiet spell. | Name, faction, hull_percent. |
| `provoke` | You fire on somebody who was not your enemy. | Name, ship_class, faction. |
| `pursued` | Somebody begins to chase you. | Name, ship_class, faction, count. |
| `escaped` | You have shaken off everybody who was chasing you. | Name, names, count. |
| `rescued` | People are taken out of the water. | Name, count, mission. |
| `encounter` | A ship comes near, for missions with an `on encounter` scene. | Name, ship_class, faction. |
| `hailed` | You hail a ship. | Name, ship_class, faction. |
| `bribed` | A ship takes your money and goes away. | Name, ship_class, faction, amount. |
| `order_given` | A ship is given orders, by you or by a script. | Name, order, ship. |
| `ship_arrived` | A ship gets where she was sent. | Name, port, ship_class, final, mission. |
| `race_finished` | You finish a race. | Mission, amount (your place), won. |
| `outfit_installed` | Something is fitted to one of your ships. | Name, outfit, ship, flagship. |
| `ship_bought` | You buy a ship. | Name, ship_class, port, amount. |
| `ship_sold` | You sell a ship. | Name, ship_class, port, amount. |
| `ship_renamed` | A ship is given a new name. | Name, previous_name, flagship. |
| `flagship_changed` | You move to another ship. | Name, ship_class. |
| `crew_hired` | Hands are taken on. | Name (the ship), count. |
| `cargo_bought` | You buy cargo. | Name and good, amount, port. |
| `cargo_sold` | You sell cargo. | Name and good, amount, port. |
| `job_accepted` | You take a job from a board. | Name, kind, port, amount. |
| `job_done` | A job is paid for. | Name, kind, port, amount. |
| `job_failed` | A job is lost. | Name, kind, cause. |
| `mission_started` | A mission is taken on. | Name, mission. |
| `mission_done` | A mission is finished. | Name, mission, amount. |
| `mission_failed` | A mission is failed. | Name, mission, cause. |
| `objective_done` | One objective is done. | Name, number, mission. |
| `deadline_near` | A mission's time is nearly up. | Name, mission, amount (days left). |
| `day_passed` | Midnight at sea. | Amount (the day of the voyage). |
| `combat_rating_changed` | Your combat rating changes. | Amount, previous, combat_rating. |
| `port_faction_changed` | A port changes hands. | Port, faction, previous_faction. |
| `port_services_changed` | A port gains or loses a service. | Port, services, shipyards. |
| `ship_faction_changed` | A ship changes sides. | Name, faction, previous_faction. |
| `entity_created` | A script makes something. | Entity_kind, entity_id, name. |
| `entity_modified` | A script changes something. | Entity_kind, entity_id. |
| `entity_deleted` | A script removes something. | Entity_kind, entity_id, name. |

In a condition, each detail has `event_` in front of it, such as `event_ship`, `event_port` or `event_amount`. In dialogue it is a [token](#words-that-are-filled-in), such as `<event_ship>`.

Things that scripts make and remove also have events of their own, such as `port_created`, `island_created` and `wreck_deleted`. `emit_event` sends out an event with any name you like.

The list lives in `tidebound/mission_triggers.py`. To add an event, name it there, and call `dispatch_mission_trigger` where it happens.

## Words that are filled in

Anything in angle brackets is filled in when the line is shown. They work in dialogue, replies, log entries and commands.

| Token | Becomes |
| --- | --- |
| `<player_name>`, `<captain>` | What the player is called. The second has "Captain" in front of it. |
| `<flagship>` or `<ship>`, `<original_ship>`, `<ship_class>` | The player's ship, the first one he had, and what kind this one is. |
| `<crew_count>`, `<max_crew>`, `<total_crew>`, `<morale>`, `<hull_percent>` | Her people and her condition. |
| `<escort_count>`, `<fleet_count>`, `<escort_name>`, `<boat>` | The rest of the fleet. `<fleet_count>` includes the flagship. |
| `<gold>`, `<cargo_load>`, `<cargo_space>`, `<cargo:rum>` | Money and goods. |
| `<current_port>`, `<last_port>`, `<nearest_port>`, `<port_faction>`, `<nearest_island>`, `<region>` | Where he is. |
| `<date>`, `<hour>`, `<weather>` | When it is, and what it's like out. |
| `<combat_rating>`, `<ships_sunk>`, `<jobs_done>`, `<standing:Merchant League>` | His reputation. |
| `<mission>`, `<source>`, `<destination>`, `<next_stop>`, `<reward>`, `<days_left>`, `<days_allowed>` | This mission. |
| `<enemy>`, `<enemies_left>`, `<battlefield>`, `<passengers>`, `<race_place>`, `<race_leader>` | More about this mission. |
| `<event_ship>`, `<event_class>`, `<event_port>`, `<event_faction>`, `<event_island>`, `<event_outfit>`, `<event_good>`, `<event_count>`, `<event_amount>` | What set off this scene. |
| `<flag:name>`, `<var:name>` | A flag, or a variable. |

The parser refuses a token that it doesn't know. To add one, give it a line in `tidebound/dialogue_tokens.py`.

### Asking the player something

```text
ask player_name `"And you'd be?"`
```

This puts a box under the question for the player to type in. `player_name` is the captain's own name, and the autosave is named after it. Any other word is kept as a variable, for `<var:word>` and `var('word')`. The first mission of each world asks for the player's name.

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
| `urgent` | Makes all the sail she can to where she is going, and doesn't stop for a fight. |
| `leisurely` | Takes her time about it. |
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

`start_expression` is checked when a declared start event occurs. It can also be used by itself, without `start_on`, in which case the mission begins as soon as the expression is true and nobody is talking. This is useful for thresholds and proximity requirements:

```text
start_expression "combat_rating >= 12 and escorts >= 3 and ship_class == 'Frigate'"
```

The expression language supports boolean `and`, `or`, `not`, comparisons, arithmetic and named functions. It can ask about:

- **The captain**: `player_name`, `gold`, `crew`, `total_crew`, `max_crew`, `morale`, `combat_rating`, `combat_kills`, `jobs`, `relics`, `unique_items`, `missions_in_hand`.
- **The ship**: `ship_name`, `original_ship`, `ship_class`, `hull`, `hull_percent`, `disabled`, `speed`, `sail_setting`, `oars_deployed`, `boat`, `in_boat`, `cargo_load`, `cargo_free_space`, `boarding`, `boarding_target`.
- **The fleet**: `escorts`, `ships` (which counts the flagship), `fleet_power`, `pursuers`, `nearby_ships`.
- **The day**: `world_time`, `day`, `hour`, `weather`, `wind_strength`, `wind_angle`, `region`, `at_sea`, `docked`, `docked_port`, `random`.
- **The port**: `current_port_faction`, `current_port_prosperity`, `current_port_services`, `current_port_shipyards`.
- **This mission**: `days_left`, `enemies_left`, `ships_lost`, `ships_arrived`, `race_place`, `stops_made`, `all_done`.
- **The event**: `event_name`, and `event_` in front of any detail in the [table of events](#scenes-and-events): `event_ship`, `event_ship_class`, `event_faction`, `event_port`, `event_island`, `event_outfit`, `event_good`, `event_order`, `event_cause`, `event_attacker`, `event_by_player`, `event_flagship`, `event_first`, `event_final`, `event_won`, `event_amount`, `event_count`, `event_x`, `event_y` and the rest.

| Function | Answers |
| --- | --- |
| `flag(key)`, `has_flag(key)`, `var(key[, scope])` | A flag or a variable. |
| `mission(title)`, `has_mission(title)`, `since_mission(title)` | Its state, whether it has been taken on, and how many seconds ago it was finished. |
| `objective_done(n)`, `objective_count(n)`, `arrived(ship)` | How this mission is getting on. |
| `visited(port)`, `visits(port)`, `landed(island)` | Where the captain has been. |
| `near_port(port[, distance])`, `distance_to_port(port)`, `near_island(name[, distance])`, `near_wreck(name)` | How close he is. |
| `ship_afloat(name)`, `ship_disabled(name)`, `ship_distance(name[, other])`, `ship_at(name, port)`, `ship_order(name)` | Any ship, by name. |
| `ships_nearby([distance[, faction]])`, `escort_count()`, `has_ship_class(class)` | How many there are, and of what. |
| `island(name, property)`, `island_known(name)`, `wreck_known(name)` | [Islands](#islands) and wrecks. |
| `outfit(name)`, `upgrade(name)`, `cargo(good)`, `standing(faction)` | What the captain has. |
| `port_faction(port)`, `port_prosperity(port)`, `port_has_service(service[, port])`, `port_has_shipyard(yard[, port])`, `shipyard_has_class(yard, class)` | Harbours. |
| `distance_to_entity(kind, name)`, `entity_exists(kind, name)`, `event(id)` | Anything else. |

To add a variable, give it a line in `tidebound/mixins/script_expressions.py`. To add a function, write a method there whose name begins with `ask_`.

For example, a mission can begin when the player comes within 900 chart units of a named island and has at least two escorts:

```text
start_expression "distance_to_entity('island', 'Whisper Cay') <= 900 and escort_count() >= 2"
```

`distance_to_entity(kind, name)` has meaningful positions for `port`, named `island`, `reef`, `wreck`, `ship`, `fleet`, and generic entities that define both `x` and `y`. A fleet uses the average position of its surviving member ships; factions, ship classes and shipyards have no map position. `entity_exists(kind, name)` can also test `fleet`, `faction`, `ship_class`, and `shipyard`. An unknown or non-positional entity is treated as very far away by `distance_to_entity`.

## Commands

These work in scenes, in replies and in events, along with the world commands in the next section.

| Command | What it does |
| --- | --- |
| `order "The Gull" sail_to "Havana" urgent` | Sends her there. Several places make a route, and the pace at the end can be left out. |
| `order "The Gull" follow "Nancy"` | Keeps her beside another ship. `player` is the flagship. |
| `order "The Gull" attack "The Kestrel"`, `repair`, `flee`, `scatter`, `hold`, `resume` | `repair` takes her alongside a crippled ship to get her moving. `flee` can name who to run from. `resume` puts her back in the line. |
| `set_pace "The Gull" leisurely` | `urgent`, `steady` or `leisurely`. |
| `set_attitude "The Gull" hostile` | `hostile`, `neutral` or `friendly`. It lasts until the player attacks her. |
| `spawn_ship "The Gull" "Sloop" friendly fleeing near="Havana" to "Tortuga"` | Puts one ship to sea. `at=5200,3100` or `near=` says where, and it is beside the player otherwise. `faction=` says whose she is. |
| `disable_ship`, `sink_ship`, `restore_ship "The Gull"` | Cripples her, sinks her, or makes her as good as new. |
| `give_ship "The Gull" "Brig"`, `take_ship "The Gull"`, `rename_ship "The Gull" "The Goose"` | Changes what the player owns. |
| `fit_outfit Lateen Cut` | Fits something to the flagship, for nothing. |
| `start_mission "Title"`, `complete_mission`, `fail_mission` | Starts, pays for or fails a mission. Without a title it is this one. |
| `complete_objective 2` | Ticks off the second objective. |
| `set_deadline 5`, `extend_deadline 3` | Days from now, and days more. A minus sign takes some away. |
| `play_scene secret_door` | Plays `on secret_door`, which can have any name. |
| `discover_island "Whisper Cay"`, `reveal_island "Whisper Cay"`, `hide_island "Whisper Cay"` | Finds an island, as if the lookout had just seen it; puts it on the chart, unseen; or takes it off the chart. None of them does anything for an island that [isn't discoverable](#islands) yet. |
| `pass_days 2` | Lets time go by, for deadlines as well. |
| `damage_ship 30` | Takes 30 parts in a hundred off the flagship's hull, but never sinks her. |
| `move_flagship 5200 3100` | Puts the flagship and her escorts somewhere else, if she is at sea. |
| `set_weather Fog 120` | `Clear`, `Cloudy`, `Rain`, `Squall`, `Storm` or `Fog`, for that many seconds at least. |
| `set_player_name "Tess"` | Gives the captain a new name. |

Where a command takes a ship, `escorts` means all of the player's own, `convoy` all the friendly ships of this mission, and `enemies` all its enemies.

To add a command, write its parser in `tidebound/script_actions.py`, and a method called `script_<name>` in `tidebound/mixins/script_actions.py`.

## Changing the world

The following commands work in dialogue actions, choice actions, and ambient mission-event actions. JSON properties are passed as a single-quoted JSON object so the mission parser keeps the entire object together.

### Create entities

```text
create_entity island "Whisper Cay" '{"x": 17000, "y": 11000, "radius": 420, "hidden": true}'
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

### Islands

Every island has a name and a set of properties, whether it was drawn in `world.mare`, generated, or made by a script. `island(name, property)` reads them in a condition: `kind`, `size` (small, middling or large), `shape` (round, oval, long or ragged), `width`, `height`, `area`, `coastline`, `region`, `description`, `terrain`, `harbours`, `hidden`, `discoverable` and `found`. Distances are in units of the finished map.

Two attributes say whether an island can be found. Set them in the world's `ISLAND_PROPERTIES`, on the island's panel in the world editor, or with `modify_entity`.

| `discoverable` | `hidden` | What happens |
| --- | --- | --- |
| true | false | The island is on the chart. This is the usual thing. |
| true | true | It's there, but no chart shows it. It goes on the chart when a ship comes close enough to see it. |
| false | either | It isn't there at all. Nobody can see it, run aground on it or land on it, not even a ship that is right on top of it. |

An island takes its harbours with it. While it isn't discoverable they don't exist either: no ship calls at them, no job mentions them, and a mission that begins in one waits. A mission that sends the player to a hidden harbour should put it on the chart when it's accepted, with `reveal_island`. While it's only hidden, its harbours are open to a captain who finds them, but they aren't on the chart, in anybody's conversation or on the job board until he has. The same goes for a region, or a faction, that has no other harbours.

This is how to keep a lost people lost until the expedition that is meant to find them:

```json
"ISLAND_PROPERTIES": {"Xanadu": {"discoverable": false, "hidden": true, "description": "There are roofs among the trees. They're made of gold."}}
```

```text
modify_entity island "Xanadu" discoverable true
```

Put the second in the mission that sends the expedition out. From then on, she's found by whoever sails close enough. With `"hidden": false` in the world, or `modify_entity island "Xanadu" hidden false` in the mission, she'd have gone straight on to the chart instead. Setting `discoverable` back to false takes her away again, unless the captain is lying in one of her harbours.

`found` can only be read. It is true once the lookout has seen an island, which also sends out `island_discovered`.

`"volcano": 900` puts one in the middle of the island, with slopes that reach that far. `LAND_TINTS` dyes the land of the whole world: `{"sand": [128, 120, 122], "grass": [226, 224, 176], "jungle": [214, 226, 196], "rock": [176, 160, 158]}` is black sand and dry grass.

A boat can land on any island, except where there is a quay in the way. The first landing on each sets the flag `landed_on:<name>`.

### Making islands, reefs, ports and ships

A new port has a market, a job board and a berth like any other. It can be given a `greeting` and some `news`, and a `harbour` from the kinds that the world editor lists. When a port is deleted, any work to do with it is called off. The Mirror Tide makes a whole coast in this way, and takes it away again.

JSON with an apostrophe in it can't go between single quotes. Put it between double ones, with a backslash before every double quote inside.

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
modify_entity island "Whisper Cay" discoverable true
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

What a captain finds after landing a boat on an island without a town comes from the `LANDFALLS` list in `world.mare`. Each entry has some `text`, and either `options` or something to `do` straight away. An option has its own `text`, a `reply` and something to `do`. The things to do are any of the commands on this page.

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

Port service keys come from the world's `PORT_SERVICE_CONFIG.PORT_SERVICE_KEYS`: `trade`, `job_board`, `shipyard`, `outfitter`, `repairs`, `harbour_news`, `fleet`, and `diplomacy`.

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

Events raised while a conversation is open are kept until it closes, and so are the scenes that they set off. Waiting scenes, waiting events and delayed actions are all saved.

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
