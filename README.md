# Mare Liberum

A top-down Caribbean sailing adventure built with Python and Pygame. Take command of a small vessel, cross a dangerous archipelago, and make your fortune among rival crowns, merchant leagues and pirate brotherhoods.

Sail between busy harbours and remote cays. Follow a long-running story, take on local work, trade goods between changing markets, hunt for treasure, explore shipwrecks, or build a fleet of your own. The sea is alive with merchant convoys, naval patrols and pirate squadrons—and they have business with one another whether you are nearby or not.

## Getting started

### Requirements

- Python 3.10 or newer
- Pygame 2.5 or newer

### Install

Download or clone the project, then open a terminal in the project directory.

Create and activate a virtual environment.

**Windows (PowerShell)**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install the game dependency:

```bash
python -m pip install -r requirements.txt
```

## Running the game

Start the game from the project directory:

```bash
python main.py
```

On systems where Python is invoked as `python3`, use `python3 main.py` instead.

The main menu lets you begin a new voyage, load a saved voyage, adjust gameplay, display and sound settings, open the Captain's Guide, or quit.

## Your first voyage

You begin in Port Royal aboard a modest sloop. An introductory encounter with Captain Elias Ward offers a modest first passage and introduces the basics of sailing, harbour work, trading, treasure and combat through conversation. Speak with the harbour office to hear local news, meet people, find work and learn about the next leads in the story.

There is no single way to spend your time. Follow the main story, accept optional adventures, carry passengers between several ports, earn money through trade, salvage wrecks, or simply explore. Many conversations are not job offers: people may share rumours, introduce a useful contact, offer a rare item, or try to sell you something of questionable value.

## The main campaign

The main story is a long Caribbean adventure that grows from a missing chart and a few dangerous passages into a struggle over who has the right to command the sea. Expect convoy ambushes, prison-hulk rescues, raids on fortified anchorages, treasure expeditions, mutinies, betrayals and major fleet battles.

## How to play

### Sailing and navigation

Your ship responds to wind, sail setting, momentum, steering, and changing weather and sea conditions. Weather shifts among clear skies, cloud, rain, squalls, storms and fog; wind and waves affect speed and turning, visibility changes in fog and rain, cannon accuracy worsens in rough weather, and severe storms can damage your hull. Ships can also encounter storm conditions while underway. Use **Up** to make sail and **Down** to reduce sail. Turn with **Left** and **Right**. Use **A / D** for port and starboard broadsides, and **W / S** for bow and stern chasers. On oared craft such as launches, cutters, sloops, yawls and xebecs, deploy the oars with **O** when the wind is unfavourable. Oars provide slower, steady propulsion and can help you manoeuvre in tight approaches. Both banks row together in a synchronized stroke.

The compass points towards your current story objective or, when you have no active story mission, a useful nearby harbour task. Open the world atlas with **M** to inspect the chart. Use the mouse wheel or **+ / -** to zoom, drag inside the chart to pan, and press **Home** to reset the atlas. The bottom selector groups and colours ports by faction or your diplomatic hostility towards them. Your living escorts appear as blue diamond markers. 

Approach a harbour slowly and press **L** to take the nearest available berth. The nine quay slots are shared with visiting ships; no berth is permanently reserved for the player. If the harbour is full, wait for a vessel to leave and try again. Docking opens the port services screen automatically. Choose **Depart** or press **L** to cast off; press **Esc** to close the screen and **E** to reopen it while still berthed.

Watch for reefs. Shoals of varied sizes are scattered through the navigable channels; their warning areas are marked in red on the chart and in the world. Crossing a reef damages the hull, with greater danger at speed. The first-mate autopilot and NPC navigation plot courses around island shores, reefs, harbour breakwaters, quay walls and piers rather than trying to sail through them.

When an enemy targets your flagship or fires on it, the simulation can automatically drop to **1×** so you have time to react. This behaviour can be switched off in **Game Settings**; when disabled, your chosen speed is maintained during combat.

### Ports, people and local work

The port services screen brings the harbour's activities into one place. Its navigation column links the port overview, trade market, job board, harbourmaster, shipyard, outfitter, repairs, fleet orders, diplomacy and captain's log. The overview presents local harbour information and news. The harbourmaster conversation handles story contracts, rumours, unusual purchases, local secrets and scams. The job board offers repeatable tasks such as cargo deliveries, letters, passenger passages and rescues. Several routine jobs can be active at the same time. 

Some authored missions have several required port calls. Follow the route in order: collect passengers, documents or other items at each waypoint, then continue to the final destination. The compass and journal show the next required stop. Visiting the final port early will not complete a mission if an intermediate call remains outstanding.

The **Shipyard** and **Outfitter** have a **Your Ships** panel. Select either the flagship or any escort to inspect its class and hull condition, rename it, jump directly to its refits, or sell it. The shipyard lets you commission a replacement flagship or add a new escort. Its catalogue is grouped, so you can browse by the vessel's intended role instead of scanning one long list. Selling the flagship transfers command to a surviving escort when one is available; the promoted vessel remains safely moored at the current berth.

The Outfitter is organised into **Hull**, **Weapons**, **Sails & Rigging**, **Cargo & Handling**, **Flags & Colours** and **Deck Appearance**. Each ship class has its own outfit-space capacity, and every fitting consumes an amount of that space. There is no arbitrary upgrade-level limit: repeatable refits can be installed for as long as the vessel has room, while major alterations such as cargo extensions use considerably more space than light fittings such as rigging. A ship's standard configuration leaves room for later customisation. The outfitter displays used and remaining space before installation. Cannon types are installed one pair at a time, allowing a ship to mix a range of cannons in the same battery; the class's maximum gunport count remains a physical limit. Installations are charged per ship and persist in the existing voyage save. Outfit definitions are authored individually in `outfits/*.mare`, with category and default selections in `outfits/catalogue.mare`. Repairs can be made to one vessel or to the entire fleet.

Hull forms change strength, speed, turning, cargo capacity and the silhouette of the vessel. Sail types affect speed and sail power, while sail designs change the canvas pattern and colours. Pirate captains can fly their colours on weathered canvas with a skull-and-crossbones mark, or commission the Black Jolly Roger Canvas at the shipyard. Choose from different ensigns, hull finishes and deck fittings such as carved figureheads, gilded rails, stern galleries, lanterns and reinforced bulwarks. Cannon types have distinct projectile speed, range, damage and reload characteristics: Long Nines reach farther, Demi-cannons hit harder, Carronades deliver heavy close-range damage and Swivel Guns reload quickly. Broadside batteries remain the standard installation; Bow & Stern Chasers add forward and aft shots. Chasers fire with **W** (forward) and **S** (aft) while at sea; broadside batteries fire with **A / D**. Crew is managed separately through **Crew Management** while docked at a settled port. Every ship class has a minimum and maximum complement; hiring raises the crew towards that class limit. Each crew member costs one gold piece per in-game week, and unpaid wages accumulate as debt. On oared craft, the number of active rowers is derived from the ship's crew complement and class limits. Press **O** to ship or deploy the oars. Rowing provides steady headway when the wind is unfavourable.

The ship catalogue ranges from small launches, cutters and sloops to xebecs, schooners, brigs, corvettes, frigates, merchantmen, galleons and ships of the line. Classes have distinct hull dimensions, handling, speed, cargo, strength, sail plans and refit limits. Cannon capacities are class-specific: a sloop can carry up to 10 guns, a frigate up to 30, and a ship of the line up to 48. Some light or cargo-focused vessels cannot take every kind of refit. Individual vessels also have their own workmanship and condition: gun quality, powder, crew readiness, aim, hull construction and maintenance vary slightly from ship to ship. These qualities affect damage, reload time, accuracy, handling and durability, and are retained in your voyage save. 

### Trading and cargo

Choose **Trade & Cargo** in the port services screen to open the market. Fifteen goods are traded across the ports, including foodstuffs, spirits, tobacco, spices, ship supplies, tools, gunpowder, silver and contraband. Prices differ by harbour and change as local stock, demand, production, consumption and trade activity change.

Buy where goods are plentiful and sell where they are scarce. The market shows indicative trade-route opportunities and estimated returns, but a price forecast is not a promise: the market may move while you are at sea. Cargo occupies hold space, and each ship class has a different capacity. Cargo-hold refits increase that capacity. The market screen shows your manifest, remaining space and purchase costs.

Trading affects more than your purse. Supplying wanted goods can ease shortages and improve a faction's prosperity and its attitude towards you. Buying up scarce stock, selling contraband or disrupting a trade route can have the opposite effect. Prosperity and shortages also influence merchant activity around the islands.

### Combat and your fleet

Hold **A** to fire the port-side battery or **D** to fire starboard. Standard batteries fire in broadsides; after the first volley, individual cannons reload independently. Bow & Stern Chasers fire forward with **W** or aft with **S** while at sea. The arrow keys alone control the sails and helm. Ships are drawn at half their former world scale, with matching collision sizes, so large vessels fit more comfortably in harbour berths. Use the mouse wheel to zoom the sailing view up to 480%. Cannon types change projectile range, damage and reload time. 

Your escorts can fight alongside you. Give them orders with **F** to fight, **H** to hold fire, **G** to gather around the flagship, or **V** to follow in formation. Fight order makes escorts pursue nearby enemies and manoeuvre for broadsides; Follow keeps them with the flagship while allowing them to defend themselves and nearby fleetmates; Gather keeps them close and prioritises enemies threatening the fleet. Firing on a normally friendly vessel turns it hostile; its surviving squadron may join the fight, and the attack can damage your standing with its faction.

Ships show progressive battle damage. A vessel that loses all its hull sinks, leaving floating wreckage that eventually disperses. Losing your flagship ends the current voyage. After sinking, load a saved voyage to continue; progress made since that save is lost. The game does not create a rescue save when your ship sinks.

### Factions and diplomacy

The six powers are the British Crown, Spanish Crown, French Crown, Merchant League, Pirate Brotherhood and Independent settlements. Tortuga, Wreckers’ Moon and Gallows Key are independent free harbours despite their pirate traffic and associations, so ordinary story visits do not automatically mean the harbour itself is at war with you. Open the diplomacy ledger with **I** to see your standing with each faction. Relationships range from hostile through neutral to friendly and are shaped by your actions: completing work, supplying scarce goods, attacking ships, sinking convoys and making gifts all have consequences.

Ports may refuse entry when their faction considers you hostile, and coastal guns can defend their approaches. You can offer a gift while docked at a faction's port or request safe conduct to repair a hostile relationship. Individual admirals and pirate captains can also remember personal encounters. Press **N** to inspect the Admirals' & Captains' Ledger.

### Treasure, wrecks and discoveries

Treasure maps lead to hidden cays and buried chests. Press **T** to review charts you have found, and use **R** when you reach a marked location to investigate or dig.

Eighteen shipwrecks lie along the sea routes. Approach a wreck and press **R** to investigate. Surface salvage is generally safer and yields more modest cargo; a dive into the flooded hull can bring greater rewards, rare keepsakes and historical discoveries, but unstable timbers, powder stores, rigging and currents can injure your ship or salvage party. Each salvage opportunity can only be attempted once.

The journal, opened with **J**, records story leads, discoveries and important events.

## Controls

| Action | Control |
| --- | --- |
| Set sails / reduce sail | **Up / Down arrow** |
| Steer | **Left / Right arrow** |
| Simulation speed | Press **+** to increase and **−** to decrease through **1×, 2×, 4×, 8×, 16×**; or click a speed button in the HUD. Automatic combat slow-down can be enabled or disabled in Game Settings |
| Deploy / stow oars | **O** |
| Fire port / starboard cannons | Hold **A / D** |
| Fire bow / stern chasers (when fitted, at sea) | **W / S** |
| Dock at nearest available berth / leave port | **L** |
| Reopen port services while docked | **E** |
| Depart from port services screen | **L** or choose **Depart** |
| Speak with harbour office | Choose **Harbourmaster** (or **Q** when the port screen is closed) |
| Open shipyard / trading | Choose **Shipyard** / **Trade & Cargo** (or **B / Y** when the port screen is closed) |
| Close port services screen | **Esc** |
| Escort fleet: fight / hold fire / gather / follow | **F / H / G / V** |
| Interact with jobs, treasure and wrecks | **R** |
| View treasure charts | **T** |
| Open world atlas | **M** |
| Centre camera on ship | **C** |
| Zoom sailing view in / out | Mouse wheel (up to 480%) |
| Zoom in / out on world atlas | Mouse wheel or **+ / -** |
| Pan world atlas | Drag inside the chart |
| First-mate autopilot to a port | Double-click its harbour marker or map icon; any arrow key takes back control |
| Reset world atlas view | **Home** |
| Open captain's journal | **J** |
| Open Admirals' & Captains' Ledger | **N** |
| Open diplomacy ledger | **I** |
| Show / hide Captain's Orders | **F1** |
| Save voyage | **F5** |
| Pause / resume | **P** |
| Pause menu (alternative) | **Esc / F9** |

The full key reference is also available in [docs/controls.md](docs/controls.md).

## Saving your voyage

Choose **Load Voyage** from the main menu to browse your named saves. During play, press **F5** to create a new named save. You can keep multiple named voyages. The game also creates or replaces a rolling **Autosave** every time you successfully dock at a harbour; this records the safe port and berth you have just reached.

A save records your last harbour and the actual berth you occupied. You can save while sailing; loading returns your flagship safely to that last berth, with your fleet and voyage progress restored. 

Save regularly before a dangerous voyage. If your flagship sinks, load the most recent Autosave or another named voyage; unsaved progress since the last docking or manual save is lost. Mission-event timers, completed encounters, world flags and event fleets are saved as part of the voyage.

## Settings

Open **Game Settings** from the main menu or pause menu to adjust text size, sound effects, sea ambience and whether combat automatically reduces simulation speed to 1×. The preferences are saved automatically and apply the next time you play. Sound can be disabled or reduced independently for effects and ambience.

## Mission scripting

See [docs/mission_scripting.md](docs/mission_scripting.md) for the expanded `.mission` authoring reference.
