from ..common import *


class ShipwreckMixin:
    # Wreck locations use the chart's design coordinate grid and are scaled at creation.

    def create_shipwreck_sites(self):
        sites = []
        for row in SHIPWRECK_DATA:
            (wreck_id, name, x, y, heading, vessel_name, age_description, description,
             hazard_description, risk_level, surface_gold, deep_gold, rare_discovery, rare_chance) = row
            wx, wy = x * WORLD_SCALE, y * WORLD_SCALE
            if any(point_in_polygon((wx, wy), polygon) for polygon in self.land):
                raise ValueError(f"Shipwreck {name} was placed on land.")
            if any(point_in_polygon((wx, wy), site.polygon)
                   or is_near_polygon_edge(wx, wy, site.polygon, 250.0 * WORLD_SCALE)
                   for site in self.treasure_sites):
                raise ValueError(f"Shipwreck {name} is too close to a treasure cay.")
            if not self.reef_clear_at(wx, wy, 250.0 * WORLD_SCALE):
                raise ValueError(f"Shipwreck {name} overlaps a reef warning zone.")
            if any(math.hypot(wx - port.x, wy - port.y) < 450.0 * WORLD_SCALE for port in self.ports):
                raise ValueError(f"Shipwreck {name} is too close to a harbour entrance.")
            if any(math.hypot(wx - site.x, wy - site.y) < 350.0 * WORLD_SCALE for site in sites):
                raise ValueError(f"Shipwreck {name} is too close to another wreck.")
            sites.append(ShipwreckSite(
                wreck_id, name, wx, wy, heading, vessel_name, age_description, description,
                hazard_description, risk_level, surface_gold, deep_gold, rare_discovery, rare_chance,
            ))
        return sites

    def nearest_shipwreck(self, maximum_distance=190.0):
        candidates = [
            (math.hypot(self.ship_x - site.x, self.ship_y - site.y), site)
            for site in getattr(self, "shipwrecks", []) if site.discovered and not site.fully_salvaged
        ]
        if not candidates:
            return None
        distance, site = min(candidates, key=lambda item: item[0])
        return site if distance <= maximum_distance else None

    def update_shipwreck_discovery(self):
        if self.docked_port:
            return
        for site in getattr(self, "shipwrecks", []):
            if site.discovered:
                continue
            distance = math.hypot(self.ship_x - site.x, self.ship_y - site.y)
            if distance <= 1850.0:
                site.discovered = True
                self.add_journal(f"The crew spotted {site.name}, {site.age_description[0].lower() + site.age_description[1:]}.")
                self.toast_message(f"There is a wreck here: {site.name}. Lie alongside and press R to look her over.", 5.0)
                self.dispatch_mission_trigger("wreck_found", {"name": site.name, "wreck": site.wreck_id, "x": site.x, "y": site.y})

    def interact_shipwreck(self):
        if self.docked_port or self.conversation or self.journal_open or self.treasure_chart_open:
            return False
        site = self.nearest_shipwreck(205.0)
        if site is None:
            return False
        if site.fully_salvaged:
            self.toast_message(f"The wreck of {site.name} has been thoroughly salvaged.", 3.0)
            return True
        nodes = [TextNode(
            f"You bring the ship alongside the broken hull of {site.name}. She was a {site.vessel_name}. Old charts describe her as {site.age_description[0].lower() + site.age_description[1:]}. {site.description} {site.hazard_description}"
        )]
        options = []
        if not site.surface_salvaged:
            options.append(OptionNode(
                f"Recover floating cargo and useful fittings (+{site.surface_gold} gold, low risk).",
                [CommandNode("wreck_surface", site.wreck_id)],
            ))
        if not site.deep_attempted:
            risk_label = "dangerous" if site.risk_level >= 3 else "risky" if site.risk_level == 2 else "cautious but uncertain"
            options.append(OptionNode(
                f"Send a salvage party into the flooded hull ({risk_label}; up to {site.deep_gold} gold and a rare find).",
                [CommandNode("wreck_deep", site.wreck_id)],
            ))
        options.append(OptionNode("Leave the wreck alone.", [CommandNode("close", "")]))
        nodes.append(ChoiceNode(options))
        self.start_custom_conversation(f"Salvage: {site.name}", nodes)
        return True

    def salvage_wreck_surface(self, wreck_id):
        site = next((item for item in self.shipwrecks if item.wreck_id == wreck_id), None)
        if site is None or site.surface_salvaged:
            return
        site.surface_salvaged = True
        self.gold += site.surface_gold
        self.add_journal(f"Salvaged floating cargo from {site.name}: {site.surface_gold} gold in recovered goods and fittings.")
        self.toast_message(f"Salvage recovered from {site.name}: +{site.surface_gold} gold.", 4.0)
        self.dispatch_mission_trigger("wreck_salvaged", {"name": site.name, "wreck": site.wreck_id, "amount": site.surface_gold})

    def salvage_wreck_deep(self, wreck_id):
        site = next((item for item in self.shipwrecks if item.wreck_id == wreck_id), None)
        if site is None or site.deep_attempted:
            return
        site.deep_attempted = True
        risk_chance = {1: 0.14, 2: 0.29, 3: 0.46}.get(site.risk_level, 0.25)
        if self.rng.random() < risk_chance:
            self.start_wreck_salvage_hazard(site)
            return
        self.award_wreck_deep_salvage(site, 1.0, 1.0)

    def start_wreck_salvage_hazard(self, site):
        incidents = [
            "A rotten support gives way with a crack like a pistol shot. The deck drops, the water surges through the hold, and the coffer is pinned beneath a spar.",
            "The wreck shifts in the swell. A trapped pocket of foul air bursts from the lower deck, the lamps gutter, and the salvage line begins to slip.",
            "A heavy cannon breaks loose in the gun deck and smashes through the passage. The way back is narrowing, but the iron-bound coffer is almost within reach.",
        ]
        incident = self.rng.choice(incidents)
        nodes = [
            TextNode(
                f"{site.hazard_description} {incident} "
                "Your people are shouting through the water. There is time for one more decision, not a second attempt."
            ),
            ChoiceNode([
                OptionNode(
                    "Cut the salvage line and surface immediately. Abandon the deep cargo; this is the safest way out.",
                    [CommandNode("wreck_abandon", site.wreck_id)],
                ),
                OptionNode(
                    "Rig a hauling line from the ship and winch the coffer free. The cargo may be lost, but nobody needs to go back below.",
                    [CommandNode("wreck_haul", site.wreck_id)],
                ),
                OptionNode(
                    "Go back below yourself and free the coffer. You may recover the full treasure, but a collapse could kill you.",
                    [CommandNode("wreck_personal_dive", site.wreck_id)],
                ),
            ]),
        ]
        self.add_journal(f"The deep salvage at {site.name} encountered a serious hazard. The crew had to choose whether to abandon the cargo or risk another attempt.")
        self.start_custom_conversation(f"Danger at {site.name}", nodes)

    def resolve_wreck_salvage_choice(self, command, wreck_id):
        if command == "wreck_personal_dive" and "|" in wreck_id:
            wreck_id, choice = wreck_id.split("|", 1)
            self.resolve_wreck_dive_choice(wreck_id, choice)
            return
        site = next((item for item in self.shipwrecks if item.wreck_id == wreck_id), None)
        if site is None or not site.deep_attempted:
            return
        risk = max(1, min(3, int(site.risk_level)))
        if command == "wreck_abandon":
            self.add_journal(f"The crew cut the lines at {site.name} and surfaced safely. The deep cargo was abandoned.")
            self.toast_message(f"Everyone is out of {site.name}. The deep cargo stays where it is.", 4.5)
            return
        if command == "wreck_haul":
            success_chance = {1: 0.78, 2: 0.65, 3: 0.52}[risk]
            if self.rng.random() < success_chance:
                self.award_wreck_deep_salvage(site, 0.82, 0.65)
            else:
                damage = {1: 5, 2: 9, 3: 14}[risk]
                self.player_hull = max(0.0, self.player_hull - damage)
                self.record_crew_casualties(None, damage, flagship=True)
                self.update_ship_disabled_state(self)
                self.player_hit_flash = max(getattr(self, "player_hit_flash", 0.0), 0.22)
                self.add_journal(f"The hauling line parted at {site.name}. The coffer was lost, and the flagship was scraped against the wreck for {int(round(damage))} hull damage. The crew got clear without the deep cargo.")
                self.toast_message(f"The line parted. Nothing came up, and the hull took {int(round(damage))}.", 4.5)
                if self.player_hull <= 0:
                    self.player_sunk()
            return
        if command == "wreck_personal_dive":
            self.start_wreck_personal_dive(site)

    def start_wreck_personal_dive(self, site):
        nodes = [
            TextNode(
                f"You take the lead down the broken companionway of {site.name}. The water presses cold against your chest, "
                "and the lantern throws a narrow, wavering strip of light across the wreck. Behind you, the salvage line "
                "runs back towards the surface. Ahead, a fallen spar has jammed the passage against the deck."
            ),
            TextNode(
                "A crewman catches your sleeve. The coffer should be beyond the obstruction, but the hull is settling "
                "with every swell. You can still turn back while the line is clear."
            ),
            ChoiceNode([
                OptionNode(
                    "Turn back now. Keep the line taut and lead everyone out before the passage closes. Abandon the deep cargo.",
                    [CommandNode("wreck_personal_dive", f"{site.wreck_id}|turn_back")],
                ),
                OptionNode(
                    "Work beneath the fallen spar, one person at a time. It is the shortest way through, but the timber is shifting.",
                    [CommandNode("wreck_personal_dive", f"{site.wreck_id}|under_spar")],
                ),
                OptionNode(
                    "Search for another way through the crew berths. It will take longer, but may avoid the jammed passage.",
                    [CommandNode("wreck_personal_dive", f"{site.wreck_id}|crew_berths")],
                ),
            ]),
        ]
        self.start_custom_conversation(f"Inside the wreck: {site.name}", nodes)

    def resolve_wreck_dive_choice(self, wreck_id, choice):
        site = next((item for item in self.shipwrecks if item.wreck_id == wreck_id), None)
        if site is None or not site.deep_attempted:
            return
        risk = max(1, min(3, int(site.risk_level)))

        if choice == "turn_back":
            self.finish_wreck_dive(site, "You turn back while the passage is still open. The crew pull you and the salvage party into daylight. The deep cargo remains in the wreck.", 0.0, 0.0)
            return

        if choice == "under_spar":
            incident_chance = {1: 0.10, 2: 0.19, 3: 0.30}[risk]
            if self.rng.random() < incident_chance:
                nodes = [
                    TextNode(
                        "The spar shifts as you crawl beneath it. A jagged beam pins your diving coat, and the water "
                        "clouds with rust and splinters. One of the crew has a hand on the beam, but it is beginning "
                        "to roll towards you."
                    ),
                    ChoiceNode([
                        OptionNode("Tell the crew to lever the beam while you pull free. Save yourself; leave the coffer.", [CommandNode("wreck_personal_dive", f"{wreck_id}|beam_escape")]),
                        OptionNode("Cut the trapped coat and force yourself through. Risk a serious injury to keep moving.", [CommandNode("wreck_personal_dive", f"{wreck_id}|beam_force")]),
                        OptionNode("Go back the way you came and abandon the dive before the beam falls.", [CommandNode("wreck_personal_dive", f"{wreck_id}|beam_retreat")]),
                    ]),
                ]
                self.start_custom_conversation(f"The shifting spar: {site.name}", nodes)
                return
            self.start_wreck_dive_stage_two(site, "under_spar")
            return

        if choice == "crew_berths":
            incident_chance = {1: 0.08, 2: 0.15, 3: 0.24}[risk]
            if self.rng.random() < incident_chance:
                nodes = [
                    TextNode(
                        "The crew berths open into a narrow passage, but the deck has tilted. Loose crockery and "
                        "timbers slide across the floorboards, and the lantern flame begins to shrink. Your line "
                        "snags on a broken bunk. The way ahead is passable, but the way back is no longer clear."
                    ),
                    ChoiceNode([
                        OptionNode("Free the line carefully, then retreat. Leave the deep cargo behind.", [CommandNode("wreck_personal_dive", f"{wreck_id}|berth_retreat")]),
                        OptionNode("Unfasten the line and continue by touch, trusting the crew to keep its other end above.", [CommandNode("wreck_personal_dive", f"{wreck_id}|berth_continue")]),
                        OptionNode("Break through the thin partition into the next compartment. It may open a shorter route, or bring the ceiling down.", [CommandNode("wreck_personal_dive", f"{wreck_id}|berth_breakthrough")]),
                    ]),
                ]
                self.start_custom_conversation(f"The tilted berths: {site.name}", nodes)
                return
            self.start_wreck_dive_stage_two(site, "crew_berths")
            return

        if choice in {"beam_escape", "berth_retreat"}:
            self.finish_wreck_dive(site, "You abandon the search and make for the surface. The crew haul you clear before the wreck can settle any further.", 0.0, 0.0)
            return

        if choice == "beam_force":
            roll = self.rng.random()
            if roll < {1: 0.07, 2: 0.14, 3: 0.23}[risk]:
                self.kill_player_in_wreck(site, "The spar rolls before you can wrench yourself free. The lantern vanishes beneath a rush of black water, and the crew never find you.")
            elif roll < {1: 0.44, 2: 0.58, 3: 0.72}[risk]:
                damage = {1: 12, 2: 21, 3: 32}[risk]
                self.damage_player_from_wreck(site, damage, "You tear free, but the beam catches your shoulder and drives you against the hull. The crew drag you out; the coffer is lost.")
            else:
                self.start_wreck_dive_stage_two(site, "under_spar")
            return

        if choice == "berth_continue":
            if self.rng.random() < {1: 0.08, 2: 0.16, 3: 0.25}[risk]:
                damage = {1: 10, 2: 18, 3: 27}[risk]
                self.damage_player_from_wreck(site, damage, "The snagged line parts as the tilted passage gives way. You find the surface by the faint glow above, but the coffer is lost.")
            else:
                self.start_wreck_dive_stage_two(site, "crew_berths")
            return

        if choice == "berth_breakthrough":
            if self.rng.random() < {1: 0.10, 2: 0.20, 3: 0.31}[risk]:
                damage = {1: 13, 2: 24, 3: 36}[risk]
                self.damage_player_from_wreck(site, damage, "The partition comes down in a shower of rotten boards. You are forced back to the surface with bruises and a torn salvage line. No cargo is recovered.")
            else:
                self.start_wreck_dive_stage_two(site, "breached_partition")
            return

        if choice in {"stage2_retreat", "stage3_retreat"}:
            self.finish_wreck_dive(site, "You decide the wreck has taken enough from you. The crew guide you back along the line and bring you safely aboard. The coffer stays below.", 0.0, 0.0)
            return

        if choice == "stage2_detour":
            self.start_wreck_dive_stage_three(site, "stern_gallery")
            return

        if choice == "stage2_force":
            incident_chance = {1: 0.12, 2: 0.23, 3: 0.35}[risk]
            if self.rng.random() < incident_chance:
                nodes = [
                    TextNode(
                        "You shoulder the warped bulkhead. It moves an inch, then the deck above groans. "
                        "A dark seam opens along the ceiling and a stream of sand and water begins pouring through. "
                        "The coffer is just beyond the door. You have only moments."
                    ),
                    ChoiceNode([
                        OptionNode("Let the door go and retreat immediately. Keep the crew alive; leave the treasure.", [CommandNode("wreck_personal_dive", f"{wreck_id}|bulkhead_retreat")]),
                        OptionNode("Jam a loose iron bar into the hinge and slip through before the gap closes.", [CommandNode("wreck_personal_dive", f"{wreck_id}|bulkhead_bar")]),
                        OptionNode("Force the door the rest of the way while the others hold the ceiling. A collapse could trap everyone.", [CommandNode("wreck_personal_dive", f"{wreck_id}|bulkhead_force")]),
                    ]),
                ]
                self.start_custom_conversation(f"The failing bulkhead: {site.name}", nodes)
            else:
                self.start_wreck_dive_stage_three(site, "forced_bulkhead")
            return

        if choice in {"bulkhead_retreat"}:
            self.finish_wreck_dive(site, "You leave the iron-bound door shut and follow the line back. The wreck keeps its coffer.", 0.0, 0.0)
            return

        if choice == "bulkhead_bar":
            if self.rng.random() < {1: 0.14, 2: 0.23, 3: 0.34}[risk]:
                self.damage_player_from_wreck(site, {1: 11, 2: 19, 3: 29}[risk], "The iron bar slips and the door slams back. You are driven against the bulkhead before the crew pull you clear. The treasure remains trapped.")
            else:
                self.start_wreck_dive_stage_three(site, "forced_bulkhead")
            return

        if choice == "bulkhead_force":
            roll = self.rng.random()
            fatal = {1: 0.13, 2: 0.24, 3: 0.36}[risk]
            if roll < fatal:
                self.kill_player_in_wreck(site, "The bulkhead tears free with the ceiling above it. The compartment folds inward, and the crew's line goes slack in their hands.")
            elif roll < fatal + {1: 0.38, 2: 0.47, 3: 0.54}[risk]:
                self.damage_player_from_wreck(site, {1: 16, 2: 27, 3: 39}[risk], "The door gives way, but the ceiling follows. You are swept back through the passage with no chance to reach the coffer.")
            else:
                self.start_wreck_dive_stage_three(site, "forced_bulkhead")
            return

        if choice == "stage3_take_loose":
            fraction = {1: 0.62, 2: 0.55, 3: 0.48}[risk]
            self.finish_wreck_dive(site, "You leave the heavy coffer where it lies and strip the loose coins, plate and small valuables into your bag. The crew haul you out before the compartment shifts again.", fraction, 0.35)
            return

        if choice == "stage3_rig":
            success = {1: 0.82, 2: 0.69, 3: 0.56}[risk] + 0.07
            if self.rng.random() < success:
                self.finish_wreck_dive(site, "You lash the coffer to the line and signal the crew. It grinds across the deck, catches once, then breaks free. You surface with the salvage party as the wreck settles behind you.", 0.82, 0.65)
            else:
                self.damage_player_from_wreck(site, {1: 8, 2: 14, 3: 22}[risk], "The line snaps under the coffer's weight. The sudden recoil throws you against the wreck, and the cargo slides into the flooded hold. The crew pull you out without it.")
            return

        if choice == "stage3_force":
            fatal = {1: 0.15, 2: 0.27, 3: 0.39}[risk]
            success = {1: 0.57, 2: 0.45, 3: 0.34}[risk]
            roll = self.rng.random()
            if roll < fatal:
                self.kill_player_in_wreck(site, "You wedge your shoulder beneath the coffer and heave. The deck tears loose above you. The crew feel the line jerk once, then disappear beneath the collapsing hull.")
            elif roll < fatal + success:
                self.finish_wreck_dive(site, "With one last effort you free the coffer and drag it into the open passage. The crew haul you aboard just as the wreck rolls over the broken deck.", 1.0, 1.0)
            else:
                self.damage_player_from_wreck(site, {1: 19, 2: 31, 3: 45}[risk], "The coffer shifts, but the deck collapses before you can free it. You escape with the crew's help, battered and empty-handed.")
            return

    def start_wreck_dive_stage_two(self, site, route):
        route_text = {
            "under_spar": "You crawl clear of the spar into the gun deck. The passage opens, but a cannon has broken loose and rests against a warped door. Beyond it, you can see the coffer's iron bands.",
            "crew_berths": "The crew berths lead into a narrow service passage. You emerge behind the gun deck, where a loose cannon blocks the direct route to the coffer.",
            "breached_partition": "The broken partition opens into the gun deck. The shortcut has saved time, but the deck is bowed and a loose cannon has rolled against the bulkhead.",
        }
        nodes = [
            TextNode(route_text.get(route, route_text["under_spar"])),
            TextNode(
                "A fresh surge drives water through the gun ports. The cannon is held only by a length of chain, "
                "and the coffer lies on the other side of the blocked passage. You can retreat, take the narrow stern "
                "gallery, or try to move the cannon before the next swell."
            ),
            ChoiceNode([
                OptionNode("Retreat along the line. You will survive, but leave the coffer where it is.", [CommandNode("wreck_personal_dive", f"{site.wreck_id}|stage2_retreat")]),
                OptionNode("Take the narrow stern gallery. It is awkward and dark, but may bring you around the obstruction.", [CommandNode("wreck_personal_dive", f"{site.wreck_id}|stage2_detour")]),
                OptionNode("Force the cannon and warped door aside. It is the direct route, but the deck may not bear the strain.", [CommandNode("wreck_personal_dive", f"{site.wreck_id}|stage2_force")]),
            ]),
        ]
        self.start_custom_conversation(f"The gun deck: {site.name}", nodes)

    def start_wreck_dive_stage_three(self, site, route):
        route_text = {
            "stern_gallery": "The stern gallery narrows to a passage between the tilted hull and a fallen cabinet. You squeeze through and find the coffer beneath a collapsed cargo net. The way back is still open, but not for long.",
            "forced_bulkhead": "You get through the warped bulkhead and reach the lower hold. The coffer is directly ahead, pinned beneath a fallen cannon carriage. The salvage line trembles in the rising current.",
        }
        nodes = [
            TextNode(route_text.get(route, route_text["stern_gallery"])),
            TextNode(
                "The iron-bound coffer is within reach. You can see loose valuables scattered around it, and the crew "
                "are signalling that the hull is moving again. You have time for one careful recovery, or one attempt "
                "to take the whole chest."
            ),
            ChoiceNode([
                OptionNode("Take only the loose valuables and retreat. A smaller reward, but the safest way to leave with something.", [CommandNode("wreck_personal_dive", f"{site.wreck_id}|stage3_take_loose")]),
                OptionNode("Secure the coffer to the hauling line and let the crew winch it free. Good odds, but the line may part.", [CommandNode("wreck_personal_dive", f"{site.wreck_id}|stage3_rig")]),
                OptionNode("Free the entire coffer yourself. The full treasure is yours if you succeed, but this may kill you.", [CommandNode("wreck_personal_dive", f"{site.wreck_id}|stage3_force")]),
            ]),
        ]
        self.start_custom_conversation(f"The lower hold: {site.name}", nodes)

    def finish_wreck_dive(self, site, description, gold_fraction, rare_fraction):
        if gold_fraction > 0.0:
            self.add_journal(f"At {site.name}, {description}")
            self.award_wreck_deep_salvage(site, gold_fraction, rare_fraction)
        else:
            self.add_journal(f"At {site.name}, {description}")
            self.toast_message(f"You came up out of {site.name} with nothing but breath.", 4.5)

    def damage_player_from_wreck(self, site, damage, description):
        self.player_hull = max(0.0, self.player_hull - damage)
        self.record_crew_casualties(None, damage, flagship=True)
        self.update_ship_disabled_state(self)
        self.player_hit_flash = max(getattr(self, "player_hit_flash", 0.0), 0.35)
        self.add_journal(f"At {site.name}, {description} Hull damage: {int(round(damage))}.")
        self.toast_message(f"You got out. The cargo did not, and the hull took {int(round(damage))}.", 5.0)
        if self.player_hull <= 0.0:
            self.player_sunk()

    def kill_player_in_wreck(self, site, description):
        self.add_journal(f"At {site.name}, {description}")
        self.toast_message("Your crew cannot reach you in time.", 6.0)
        self.player_sunk()

    def award_wreck_deep_salvage(self, site, gold_fraction=1.0, rare_fraction=1.0):
        recovered = max(0, int(site.deep_gold * gold_fraction))
        self.gold += recovered
        self.add_journal(f"A successful dive at {site.name} recovered valuable cargo worth {recovered} gold.")
        self.toast_message(f"Deep salvage from {site.name}: +{recovered} gold.", 4.0)
        self.dispatch_mission_trigger("wreck_salvaged", {"name": site.name, "wreck": site.wreck_id, "amount": recovered})
        rare_chance = site.rare_chance * rare_fraction
        if self.rng.random() < rare_chance and site.rare_discovery not in self.unique_items:
            site.rare_found = True
            self.unique_items.append(site.rare_discovery)
            self.add_journal(f"Found something out of the common way in {site.name}: {site.rare_discovery}.")
            self.toast_message(f"Something out of the common way: {site.rare_discovery}.", 5.5)
