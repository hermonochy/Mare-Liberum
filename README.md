# Mare Liberum

**An open sea. A world of discovery. A captain's freedom.**

Mare Liberum is an open-world maritime role-playing game set during the Age of Sail. Take command of your own vessel, explore distant waters, establish trade routes, engage in naval warfare and become involved in the stories and conflicts of the world around you.

Beginning as an independent captain, you are free to determine your own ambitions. Become a prosperous merchant, a feared pirate, a respected naval commander or an explorer venturing beyond the boundaries of established charts. Your reputation, relationships, discoveries and decisions shape your journey.

## Features

### An Open Maritime World

Explore a continuous ocean populated by islands, bustling harbours, independent settlements, pirate strongholds and abandoned ports. Sail freely between destinations without being restricted to predetermined routes. Each settlement has its own history, economy, faction allegiance and available services, providing different opportunities for trade, exploration and adventure.

### Stories and Adventures

Discover extensive storylines through conversations, encounters at sea and visits to ports. Become involved in political conflicts, scientific expeditions, personal adventures and mysterious discoveries. Missions range from short independent encounters to substantial interconnected campaigns, with dialogue choices allowing you to influence events and determine your involvement. An illustrated parchment-style dialogue interface preserves conversation history, and the captain's log keeps your next lead, your loose threads and everyone you have met.

### Naval Combat

Engage hostile vessels in real-time naval battles where positioning, manoeuvrability, wind conditions and armament influence the outcome. Bring your broadsides to bear, pursue fleeing opponents or use your vessel's strengths to escape unfavourable engagements. Ships can be disabled before being destroyed, creating opportunities for assistance and recovery. Different vessels and weapons support a variety of combat styles, from agile raiders to heavily armed warships. Every captain has a character of their own: patrols go hunting for pirates, some merchants fight and some run, and a few would sooner sink than strike.

### Ships and Customisation

Acquire vessels ranging from modest sloops and merchant ships to powerful frigates, galleys and enormous warships. Each ship has its own characteristics, including speed, manoeuvrability, durability, cargo capacity, crew complement and armament. Customise your vessels with cannons, sails, oars and specialist outfits to suit your preferred activities. Different shipyards and outfitters offer distinct selections, rewarding exploration and visits to unfamiliar settlements. Carry a raft, a longboat or a pinnace on deck, to land where there is no harbour, to cross a reef, or to get away in when all else is lost.

### Fleet Management

Expand beyond a single vessel by acquiring and commanding a fleet. Assemble ships with complementary capabilities, combining cargo carriers, escorts and dedicated warships according to your needs. Manage your fleet's condition, equipment and crew while balancing military strength against the practical costs of maintaining multiple vessels.

### Trade and Economy

Purchase and transport commodities between settlements, exploiting differences in supply, demand and local prices. Prosperity, geographical location and faction ownership influence the commercial opportunities available at each port. Invest your earnings in better ships, equipment and repairs, gradually expanding your capabilities and establishing yourself as a successful independent captain.

### Factions and Reputation

The seas are inhabited by competing maritime powers, commercial organisations, independent captains and pirates. Your actions influence your relationships with these factions, affecting how their vessels and settlements respond to you. Become involved in their conflicts, earn their trust or challenge their authority. The political landscape changes as the stories of the world unfold: harbours change their flags, new fleets put to sea, ruined towns light their fires again, and the talk on the quay keeps up with all of it.

### Exploration and Discovery

Venture beyond established trade routes to discover isolated islands, abandoned settlements, hidden treasures and unfamiliar cultures. Exploration can reveal new commercial opportunities, specialist equipment and adventures unavailable in familiar waters. Not every discovery is marked on a chart, and some of the world's most intriguing secrets lie far from its busiest harbours.

### Sailing and Navigation

Navigate a continuous maritime environment in which wind, sail configuration, rowing capabilities and vessel characteristics affect movement. Take direct control of your ship or use navigational assistance when undertaking longer voyages. The world map provides an overview of settlements, destinations and maritime routes, allowing you to plan journeys across the open sea.

---

Mare Liberum supports multiple independent worlds, each with its own geography, settlements, factions, history and missions. Rather than being restricted to a single campaign, players can experience entirely different maritime adventures within the same game:

| World | How it begins |
| --- | --- |
| **The Caribbean** | You've bought a ship at auction that nobody else would bid for. Somebody on the quay seems to know her. |
| **The Isles of Ember** | The mountain knocks at six every morning, and everybody gets up. Today he knocks twice, and there used to be three. The whole town's cheering. |
| **The Mirror Tide** | You sign the register in a harbour where you've never been. Your name's there already, in your own handwriting, nineteen days ago. |

The world and mission formats also allow custom content to be created and shared without modifying the underlying game engine, and there is a [world editor](./docs/world_editor.md) to do it with.

## Controls and Documentation

The [Captain's Guide](./docs/controls.md) provides a comprehensive explanation of sailing, navigation, combat, trading, fleet management and the game's interfaces, alongside a complete keyboard and mouse reference.

## Getting Started

### Requirements

- Python 3
- Pygame-ce

### Installation

Clone or download the repository and install the required dependencies.

```bash
pip install pygame-ce
```

Launch the game from its root directory:

```bash
python main.py
```

To begin straight away in one world, give the name of its folder, as in `python main.py isles_of_ember`.

Start a new game, select a world and begin your career as an independent captain. The game provides introductory guidance and an accessible controls reference to help new players become familiar with its mechanics.

## Project Layout

| Path | Contents |
| --- | --- |
| `tidebound/game.py`, `tidebound/mixins/` | The game: one mixin for each area of play or screen |
| `tidebound/sailing.py`, `mixins/sailing.py` | How wind, sails, oars and hull move a ship. Every ship goes through here, whoever has the helm |
| `tidebound/ship_attributes.py`, `mixins/conduct.py` | What ships are like, and what they do about it |
| `mixins/orders.py`, `mixins/sea_routes.py` | Ships with somewhere to go: orders, convoys and long courses round islands |
| `mixins/hailing.py` | Talking to other ships |
| `tidebound/archipelago.py` | The land, harbours and reefs that a world's data describes, for the game and the editor alike |
| `tidebound/harbour_geometry.py`, `settlements.py`, `graphics/towns.py` | The kinds of harbour and town, how they are laid out, and how they are painted |
| `tidebound/islands.py`, `mixins/islands.py` | Every island's name and properties |
| `tidebound/audio.py`, `mixins/sound.py` | The mixer, and what the captain hears |
| `tidebound/graphics/` | Sea, islands, towns, light, wakes and the interface kit, independent of the rules |
| `tidebound/mission_system.py`, `dialogue.py` | The mission language and conversations |
| `mixins/mission_offers.py` | Who comes to find the captain, and when |
| `mixins/missions.py`, `tidebound/mission_progress.py` | The missions in hand, from the offer to the pay |
| `tidebound/objectives.py`, `mission_triggers.py`, `script_actions.py`, `dialogue_tokens.py` | What missions can ask for, react to, do and say |
| `tidebound/contracts.py` | What work is worth, and how long it is given |
| `editor.py`, `tidebound/world_editor/` | The [world editor](./docs/world_editor.md) |
| `tidebound/world_format.py` | What a `world.mare` file may hold, for the game, the editor and the tools |
| `world/<id>/` | A world: `world.mare` for its data and `missions/` for its stories |
| `ships/`, `outfits/` | Ship classes and fittings. A ship with a `stowed_space` can be carried by others, and is sold by outfitters |
| `assets/` | Textures, illustrations, fonts and sound |
| `tools/` | Mission checks, prices and playtests, and the scripts that make the textures, illustrations and sounds |
| `docs/` | The captain's guide, [mission scripting](./docs/mission_scripting.md), the [world editor](./docs/world_editor.md) and the story bibles of [the Isles of Ember](./docs/story_bible_isles_of_ember.md) and [the Mirror Tide](./docs/story_bible_mirror_tide.md), which give away the plot |

The images in `assets/textures`, most of those in `assets/dialogue/illustrations` and the sounds in `assets/audio` are generated. To change them, edit the recipe and run it again. This needs `numpy`, and `soundfile` for the sounds. The game itself needs neither.

```bash
python tools/bake_textures.py
python tools/bake_illustrations.py
python tools/bake_sounds.py
```

The creaking of the hull comes from a recording, `tools/recordings/wooden_hull_creak.mp3`. To use a recording for any other sound, put it in `assets/audio` under the same name, as `.ogg` or `.wav`. A name can have several takes, numbered `_1`, `_2` and so on.

## Inspiration

Mare Liberum is inspired in part by [Endless Sky](https://endless-sky.github.io/). Mare Liberum develops these ideas within its own Age of Sail setting, with distinct sailing mechanics, naval combat, maritime economies and original worlds and storylines.

## Development

Mare Liberum is currently in active development. Its gameplay mechanics, narrative content, interface and development tools continue to evolve.

The project aims to combine the freedom of an open-world maritime sandbox with the depth of a narrative role-playing game, placing particular emphasis on exploration, meaningful progression and memorable adventures.

Bug reports, constructive feedback and suggestions are welcome.

## Credits

Pirata One, IM Fell English and Alegreya are used under the SIL Open Font License. See `assets/fonts/LICENSES.txt`. 