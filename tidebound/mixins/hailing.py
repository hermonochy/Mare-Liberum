import json

from ..common import *

HAILING_DISTANCE = 950.0
SIGNAL_DISTANCE = 9000.0
LEAGUE = 300.0
HOME = "__player__"
HAGGLING = (1.0, 0.88, 0.74)
BRIBES = (1.0, 0.6, 0.3)
ODDS_THAT_FRIGHTEN = 1.5
SPARE_HANDS = 12
PORTS_TO_OFFER = 9


class HailingMixin:
    """Talking to the ship you have selected: help, bribes, trade, threats and news, and orders for your own."""

    def hail_selected_ship(self):
        """Open the speaking trumpet to the selected ship. False if there is nobody selected to talk to."""
        ship = self.selected_vessel_is_available()
        if ship is None or ship is self:
            return False
        own = ship in self.fleet
        if ship.sinking or ship.hull <= 0:
            self.toast_message(f"There is nobody left aboard {ship.name} to answer.", 3.0)
            return True
        reach = SIGNAL_DISTANCE if own else HAILING_DISTANCE
        if self.distance_between(ship, self) > reach:
            if self.something_to_work_here():
                return False
            self.toast_message(f"{ship.name} is {self.distance_between(ship, self) / LEAGUE:.1f} leagues off. Come within {reach / LEAGUE:.0f} to hail her.", 3.5)
            return True
        self.dispatch_mission_trigger("hailed", {"name": ship.name, "ship_class": ship.ship_type, "faction": getattr(ship, "faction", ""), "x": ship.x, "y": ship.y})
        if self.conversation is None:
            self.open_hail(ship)
        return True

    def open_hail(self, ship, opening=""):
        hostile = not self.vessel_is_non_hostile_to_player(ship)
        if ship in self.fleet:
            opening = opening or f"The signal goes up, and {ship.name} answers it. \"Ready when you are, {self.hail_address()}.\""
            options = self.escort_replies(ship)
        elif hostile:
            opening = opening or self.hostile_greeting(ship)
            options = self.hostile_replies(ship)
        else:
            opening = opening or self.civil_greeting(ship)
            options = self.civil_replies(ship)
        self.say_to(ship, opening, [*options, ("Nothing more. Carry on.", None)])

    def hail_address(self):
        return "captain" if self.player_name == self.DEFAULT_PLAYER_NAME else f"Captain {self.player_name}"

    def say_to(self, ship, text, replies):
        """One exchange. A reply with no answer ends the conversation."""
        options = [OptionNode(words, [CommandNode("hail", json.dumps({"ship": ship.name, **answer})) if answer else CommandNode("close")]) for words, answer in replies]
        self.start_custom_conversation(ship.name, [TextNode(text), ChoiceNode(options)])
        if self.conversation is not None:
            self.conversation.vessel = ship

    def last_word(self, ship, text):
        self.start_custom_conversation(ship.name, [TextNode(text)])
        if self.conversation is not None:
            self.conversation.vessel = ship

    def answer_hail(self, value):
        """Carry out what the captain chose to say. Each `say` has a method of its own, called hail_<say>."""
        answer = json.loads(value)
        ship = self.vessel_named(answer.pop("ship"))
        if ship is None or ship is self:
            self.toast_message("There is no answer.", 2.5)
            return
        getattr(self, f"hail_{answer.pop('say')}")(ship, **answer)

    def crowd_about(self, ship):
        """She and whoever is in company with her."""
        fleet_id = getattr(ship, "fleet_id", "")
        others = self.pirates if isinstance(ship, PirateShip) else self.traffic_ships
        return [other for other in others if other is ship or fleet_id and other.fleet_id == fleet_id and other.hull > 0]

    def strength_of(self, ships):
        return sum(self.vessel_combat_power(SHIP_CLASSES[ship.ship_type]["hull"], SHIP_CLASSES[ship.ship_type]["guns"], ship.hull / max(1, ship.max_hull)) for ship in ships)

    def civil_greeting(self, ship):
        rig = ship.ship_type.lower()
        who = {"merchant": f"a merchant {rig}", "fishing": f"a fishing {rig}", "naval patrol": f"a {rig} on patrol", "mail packet": "a mail packet", "whaler": "a whaler"}.get(getattr(ship, "role", ""), f"a {rig}")
        warmth = "\"Well met! What can we do for you?\"" if ship.player_attitude == "friendly" else "\"We hear you. What do you want?\""
        if self.ship_is_disabled(ship):
            return f"{ship.name}, {who} under {ship.faction} colours, is lying dead in the water. Somebody at her rail is waving a shirt. \"Any chance of a hand?\""
        return f"{ship.name}, {who} under {ship.faction} colours, backs her topsail to let you come within hail. {warmth}"

    def civil_replies(self, ship):
        replies = []
        if self.ship_is_disabled(self):
            replies.append(("We're crippled, and drifting. Will you come and help us?", {"say": "help"}))
        elif self.ship_is_disabled(ship):
            replies.append(("Hold on. We're coming alongside to help.", {"say": "offer_help"}))
        crippled = next((escort for _, escort in self.personal_fleet_entries() if self.ship_is_disabled(escort)), None)
        if crippled is not None and not self.ship_is_disabled(ship):
            replies.append((f"{crippled.name} over there is crippled. Could you see to her?", {"say": "help", "whom": crippled.name}))
        if self.player_crew < ship_crew_limits(self.current_ship)[0] and not ship.hail_memory.get("lent_hands"):
            replies.append(("We're short of hands. Can you spare any?", {"say": "hands"}))
        if getattr(ship, "trade_cargo", 0) > 0 and ship.trade_good in TRADE_GOODS_BY_ID:
            replies.append((f"Would you sell some of that {TRADE_GOODS_BY_ID[ship.trade_good]['name'].lower()}?", {"say": "buy"}))
        if self.goods_to_offer(ship):
            replies.append(("I've something in the hold that you might like.", {"say": "sell"}))
        replies.append(("What's the news?", {"say": "news"}))
        replies.append(("Where are you bound?", {"say": "bound"}))
        if getattr(ship, "mission_id", "") and not getattr(ship, "racing", False):
            if ship.orders.get("kind") == "sail_to" and not ship.orders.get("arrived"):
                replies.append(("Keep close to me for now.", {"say": "company", "order": "follow"}))
                replies.append(("Run for it. We'll hold them off.", {"say": "company", "order": "flee"}))
            elif ship.orders.get("then"):
                replies.append(("All clear. Carry on to where you were going.", {"say": "company", "order": "carry_on"}))
        elif ship in self.traffic_ships:
            replies.append(("Strike your colours and hand over what you're carrying.", {"say": "rob"}))
        return replies

    def hail_offer_help(self, ship):
        self.start_repair_autopilot(ship)

    def hail_help(self, ship, whom=HOME):
        """Ask her to get a crippled ship moving again. Friends do it for nothing, and others have to be paid."""
        asked_by = "you" if whom == HOME else whom
        if not self.fit_to_fight(ship):
            self.last_word(ship, "\"We'd like nothing better, but look at us.\"")
        elif ship.player_attitude == "friendly" or self.faction_standing(ship.faction) >= 10 or ship.mission_id:
            self.give_orders(ship, "repair", other=whom, pace="urgent")
            self.last_word(ship, f"\"Stand by. We'll bring the carpenter over to {asked_by}.\" She puts her helm over and heads towards {'you' if whom == HOME else 'her'}.")
        else:
            fee = max(25, round(SHIP_CLASSES[self.current_ship]["cost"] * 0.012))
            self.say_to(ship, f"There is some talk at the rail. \"We've a schedule to keep. {fee:,} gold would cover it.\"", [
                (f"Agreed. {fee:,} gold.", {"say": "pay_for_help", "whom": whom, "fee": fee}) if self.gold >= fee else ("I haven't got that much.", {"say": "plead", "whom": whom}),
                ("Have you never needed help yourself?", {"say": "plead", "whom": whom}), ("Then never mind.", None),
            ])

    def hail_pay_for_help(self, ship, whom, fee):
        if self.gold < fee:
            return
        self.gold -= fee
        self.add_journal(f"Paid {ship.name} {fee:,} gold to help us at sea.")
        self.give_orders(ship, "repair", other=whom, pace="urgent")
        self.last_word(ship, "\"That'll do nicely. Stand by for a line.\"")

    def hail_plead(self, ship, whom):
        if ship.hail_memory.get("pleaded") is None:
            ship.hail_memory["pleaded"] = self.rng.random() < 0.55
        if ship.hail_memory["pleaded"]:
            self.give_orders(ship, "repair", other=whom)
            self.last_word(ship, "A long silence. \"...Yes. All right. You'd have to say that, wouldn't you? Stand by.\"")
        else:
            self.last_word(ship, "\"Often. It cost me more than that, too. Good day to you.\"")

    def hail_hands(self, ship):
        minimum = ship_crew_limits(ship.ship_type)[0]
        spare = min(SPARE_HANDS, max(0, ship.crew - minimum) + (3 if ship.player_attitude == "friendly" else 0), ship_crew_limits(self.current_ship)[0] - self.player_crew)
        ship.hail_memory["lent_hands"] = True
        if spare <= 0 or ship.player_attitude != "friendly" and self.rng.random() < 0.4:
            self.last_word(ship, "\"I can't work this one as it is. Try the next harbour.\"")
            return
        ship.crew -= spare
        self.player_crew += spare
        self.dispatch_mission_trigger("crew_hired", {"name": self.player_ship_name, "count": spare, "amount": spare})
        self.last_word(ship, f"\"There's {spare} here who say they've never got on with our cook. You're welcome to them.\" A boat brings them across.")

    def hail_bound(self, ship):
        orders = ship.orders.get("then") or ship.orders
        stop = next((stop["port"] for stop in orders.get("stops", [])[orders.get("index", 0):] if "port" in stop), getattr(ship, "destination", ""))
        errand = {"merchant": "with a hold full of other people's property", "fishing": "once the nets are in", "naval patrol": "by way of everywhere else. Keep your guns in, please",
                  "mail packet": "and we are late already", "whaler": "and I'd keep upwind of us if I were you"}.get(getattr(ship, "role", ""), "if the wind allows")
        self.open_hail(ship, f"\"{stop}, {errand}.\"" if stop else "\"Nowhere in particular. It's a good trade to be in.\"")

    def hail_news(self, ship):
        """Whatever she can tell you that is true and worth knowing."""
        items = []
        raider = min((pirate for pirate in self.pirates if not pirate.dead and pirate.hull > 0 and not self.vessel_is_non_hostile_to_player(pirate)),
                     key=lambda pirate: self.distance_between(pirate, ship), default=None)
        if raider is not None and self.distance_between(raider, ship) < 9000.0:
            items.append(f"\"We saw {raider.name} {self.distance_between(raider, self) / LEAGUE:.0f} leagues to the {self.bearing_name(raider)} of here. Go round her, if you've any sense.\"")
        if self.last_docked_port and getattr(ship, "trade_good", "") in TRADE_GOODS_BY_ID:
            dearest = max((port for port in self.known_ports() if self.market_record(port.name, ship.trade_good)), key=lambda port: self.market_sell_price(port.name, ship.trade_good), default=None)
            if dearest is not None:
                items.append(f"\"They're paying {self.market_sell_price(dearest.name, ship.trade_good)} gold for {TRADE_GOODS_BY_ID[ship.trade_good]['name'].lower()} at {dearest.name}. I'd go myself, but I've promised this lot elsewhere.\"")
        wreck = next((wreck for wreck in self.shipwrecks if not wreck.discovered and math.hypot(wreck.x - ship.x, wreck.y - ship.y) < 6000.0), None)
        if wreck is not None:
            port = min(self.known_ports(), key=lambda port: math.hypot(port.x - wreck.x, port.y - wreck.y))
            items.append(f"\"There's something on the bottom not far from {port.name}. We saw timbers. We didn't stop.\"")
        items.append(f"\"Nothing worth shouting. It's {self.weather_name.lower()} where you are and it was {self.weather_name.lower()} where we were.\"")
        heard = ship.hail_memory.get("news", 0)
        ship.hail_memory["news"] = heard + 1
        self.open_hail(ship, items[heard] if heard < len(items) else "\"That's all of it, and the last bit I made up.\"")

    def bearing_name(self, ship):
        return cardinal(math.degrees(math.atan2(ship.y - self.ship_y, ship.x - self.ship_x)))

    def hail_company(self, ship, order):
        """A word to a ship that is in your charge."""
        if order == "carry_on":
            self.finish_orders(ship)
            self.last_word(ship, "\"Right. Making sail.\"")
            return
        self.give_orders(ship, order, other=HOME if order == "follow" else "")
        self.last_word(ship, "\"We'll be right behind you.\"" if order == "follow" else "\"You don't have to tell us twice!\"")

    def fair_sea_price(self, good_id):
        """The going rate hereabouts, taken from the three nearest markets."""
        markets = sorted((port for port in self.ports if self.market_record(port.name, good_id)), key=lambda port: math.hypot(port.x - self.ship_x, port.y - self.ship_y))[:3]
        return sum(self.market_mid_price(port.name, good_id) for port in markets) / len(markets) if markets else TRADE_GOODS_BY_ID[good_id]["base"]

    def her_price(self, ship, good_id, selling):
        """What she asks for her own goods, or offers for yours. It stays the same however often you ask."""
        key = f"{'asks' if selling else 'bids'}:{good_id}"
        if key not in ship.hail_memory:
            leaning = 0.08 if ship.player_attitude == "friendly" else 0.0
            share = self.rng.uniform(1.0, 1.28) - leaning if selling else self.rng.uniform(0.78, 1.02) + leaning
            ship.hail_memory[key] = max(1, round(self.fair_sea_price(good_id) * share))
        return ship.hail_memory[key]

    def goods_to_offer(self, ship):
        if getattr(ship, "role", "") not in {"merchant", "whaler", "mail packet"} or ship.hail_memory.get("bought"):
            return []
        cargo = [(quantity, good_id) for good_id, quantity in self.cargo_hold.items() if quantity > 0 and good_id in TRADE_GOODS_BY_ID and good_id != ship.trade_good]
        return [good_id for _, good_id in sorted(cargo, reverse=True)[:4]]

    def lot_wanted(self, ship, good_id, selling, price):
        """How many can change hands at a price."""
        if selling:
            return max(0, min(ship.trade_cargo, int(self.cargo_free_space() // TRADE_GOODS_BY_ID[good_id]["space"]), self.gold // max(1, price)))
        return min(self.cargo_quantity(good_id), 30)

    def hail_buy(self, ship):
        self.bargain_over(ship, ship.trade_good, True, self.her_price(ship, ship.trade_good, True))

    def hail_sell(self, ship):
        goods = self.goods_to_offer(ship)
        self.say_to(ship, "\"Go on. What have you got?\"", [
            *((f"{TRADE_GOODS_BY_ID[good_id]['name']}. I have {self.cargo_quantity(good_id)}.", {"say": "offer_goods", "good": good_id}) for good_id in goods), ("Nothing, now I think of it.", None),
        ])

    def hail_offer_goods(self, ship, good):
        self.bargain_over(ship, good, False, self.her_price(ship, good, False))

    def bargain_over(self, ship, good_id, selling, price, remark=""):
        name = TRADE_GOODS_BY_ID[good_id]["name"].lower()
        lot = self.lot_wanted(ship, good_id, selling, price)
        if lot <= 0:
            self.open_hail(ship, "Her mate looks at your waterline, and then at your coat. \"You've no room for it,\" he calls, \"or no money. I can't tell which from here.\"")
            return
        halves = sorted({lot, max(1, lot // 2)}, reverse=True)
        verb = "Buy" if selling else "Sell"
        words = f"\"{name.capitalize()}? {price} gold each, {'and you fetch it' if selling else 'and I can take ' + str(lot)}.\" The going rate in these waters is about {self.fair_sea_price(good_id):.0f}."
        terms = {"good": good_id, "selling": selling, "price": price}
        replies = [(f"{verb} {count} for {count * price:,} gold.", {"say": "deal", "count": count, **terms}) for count in halves]
        if not ship.hail_memory.get(f"haggled:{good_id}"):
            for share in HAGGLING[1:]:
                offer = max(1, round(price * share if selling else price / share))
                if offer != price:
                    replies.append((f"I was thinking of {offer}.", {"say": "haggle", "offer": offer, **terms}))
        self.say_to(ship, remark or words, [*replies, ("No, thank you.", None)])

    def hail_haggle(self, ship, good, selling, price, offer):
        """One attempt each. Ask for a little and you will probably get it, and ask for a lot and she may be offended."""
        ship.hail_memory[f"haggled:{good}"] = True
        greed = abs(offer - price) / max(1, price)
        chance = (0.95 if ship.player_attitude == "friendly" else 0.8) - greed * 2.0
        if self.rng.random() < chance:
            ship.hail_memory[f"{'asks' if selling else 'bids'}:{good}"] = offer
            self.bargain_over(ship, good, selling, offer, f"\"{offer}. Oh, go on, then. {offer} it is, and don't tell the owners.\"")
        elif greed > 0.3 and self.rng.random() < 0.5:
            ship.hail_memory["bought"] = True
            ship.hail_memory[f"asks:{good}"] = round(price * 1.1)
            self.last_word(ship, f"\"{offer}?\" There is laughter along the rail, and then her sails fill. \"Good day to you, {self.hail_address()}!\"")
        else:
            self.bargain_over(ship, good, selling, price, f"\"{offer}? No. {price}, as I said. I've a family, and so has the cook.\"")

    def hail_deal(self, ship, good, selling, price, count):
        count = min(count, self.lot_wanted(ship, good, selling, price))
        if count <= 0:
            return
        name, total = TRADE_GOODS_BY_ID[good]["name"], count * price
        if selling:
            held = self.cargo_quantity(good)
            basis = float(self.cargo_average_cost.get(good, 0.0)) * held
            self.gold -= total
            self.cargo_hold[good] = held + count
            self.cargo_average_cost[good] = round((basis + total) / (held + count), 2)
            ship.trade_cargo -= count
        else:
            self.gold += total
            self.modify_event_cargo(good, -count)
            ship.hail_memory["bought"] = True
        self.trade_ledger["trades"] += 1
        self.trade_ledger["trade_volume"] += total
        self.add_journal(f"{'Bought' if selling else 'Sold'} {count} {name} {'from' if selling else 'to'} {ship.name} at sea, for {total:,} gold.")
        self.dispatch_mission_trigger("cargo_bought" if selling else "cargo_sold", {"name": good, "good": good, "amount": count, "ship": ship.name, "port": "", "price": price})
        if self.conversation is None:
            self.last_word(ship, f"The boats go back and forth for an hour. {count} {name.lower()} {'come' if selling else 'go'} over the rail, and {total:,} gold goes the other way.")

    def hostile_greeting(self, ship):
        if self.ship_is_disabled(ship):
            return f"{ship.name} is a wreck, and everybody aboard her knows it. They are watching your guns. Nobody is shouting any more."
        return f"Somebody climbs {ship.name}'s rail with a speaking trumpet. \"Save your breath, {self.hail_address()}! Unless you have something to say with money in it!\""

    def hostile_replies(self, ship):
        if self.ship_is_disabled(ship):
            return [("Strike your colours, and nobody else need be hurt.", {"say": "surrender"})] if not ship.has("yielding") else []
        replies = []
        if not ship.hail_memory.get("done_talking"):
            asking = self.bribe_asked(ship)
            replies += [(f"Would {max(1, round(asking * share)):,} gold change your mind?", {"say": "bribe", "amount": max(1, round(asking * share))})
                        for share in BRIBES if self.gold >= max(1, round(asking * share))]
            replies.append(("Look at my guns, and think again.", {"say": "threaten"}))
        if self.ship_is_disabled(self):
            replies.append(("We're helpless. In the name of mercy!", {"say": "mercy"}))
        return replies

    def bribe_asked(self, ship):
        """What it would take to send her, and whoever is with her, somewhere else."""
        if "price" not in ship.hail_memory:
            ships = self.crowd_about(ship)
            worth = sum(SHIP_CLASSES[other.ship_type]["cost"] for other in ships) * 0.006
            purse = self.gold * 0.12
            ship.hail_memory["price"] = int(round(clamp(worth + purse, 40.0, 20000.0) / 5.0) * 5)
        return ship.hail_memory["price"]

    def cannot_be_bought(self, ship):
        return getattr(ship, "objective_target", False) or getattr(ship, "mission_target", "") or ship.has("hunting") and getattr(ship, "mission_id", "")

    def hail_bribe(self, ship, amount):
        if self.gold < amount:
            return
        if self.cannot_be_bought(ship):
            ship.hail_memory["done_talking"] = True
            self.last_word(ship, "The trumpet is silent for a moment. \"That's a handsome sum,\" says the voice, \"and somebody else has already paid a handsomer one.\"")
            return
        share = amount / self.bribe_asked(ship)
        stubborn = 0.15 * ship.has("aggressive") + 0.1 * ship.has("veteran")
        if self.rng.random() < share * 1.02 - stubborn * (1.0 - share) * 3.0:
            self.gold -= amount
            for other in self.crowd_about(ship):
                self.change_attitude(other, "neutral")
                if isinstance(other, PirateShip):
                    other.post, other.search_point = [], []
                self.give_orders(other, "flee", other=HOME, pace="steady")
            self.add_journal(f"Paid {ship.name} {amount:,} gold to leave us alone.")
            self.dispatch_mission_trigger("bribed", {"name": ship.name, "ship_class": ship.ship_type, "faction": ship.faction, "amount": amount})
            if self.conversation is None:
                self.last_word(ship, "A boat comes across, and somebody in it counts the money twice. \"We never saw you,\" they say, and they pull away.")
            return
        ship.hail_memory["refusals"] = ship.hail_memory.get("refusals", 0) + 1
        ship.hail_memory["done_talking"] = ship.hail_memory["refusals"] >= 2
        answer = "\"No more talk!\" The trumpet goes over the side, and the gun ports open." if ship.hail_memory["done_talking"] else "\"Is that what you think we're worth? Try again, and think about it first.\""
        self.last_word(ship, answer) if ship.hail_memory["done_talking"] else self.open_hail(ship, answer)

    def hail_threaten(self, ship):
        ship.hail_memory["done_talking"] = True
        odds = self.player_fleet_power() / max(0.01, self.strength_of(self.crowd_about(ship)))
        nerve = ODDS_THAT_FRIGHTEN + 0.6 * ship.has("aggressive") + 0.5 * ship.has("veteran") - 0.5 * ship.has("fleeing")
        if not self.cannot_be_bought(ship) and not self.ship_is_disabled(self) and self.rng.random() < clamp((odds - nerve) * 0.45, 0.0, 0.9):
            for other in self.crowd_about(ship):
                self.give_orders(other, "flee", other=HOME)
            self.last_word(ship, "There is a pause while somebody counts your gun ports. Then the helm goes over. \"Another day, then!\"")
        else:
            self.last_word(ship, "They look. They go on looking. Then they all laugh at once.")

    def hail_mercy(self, ship):
        ship.hail_memory["done_talking"] = True
        if ship.has("fighting") and not ship.has("aggressive") and not self.cannot_be_bought(ship) and self.rng.random() < 0.4:
            self.change_attitude(ship, "neutral")
            self.last_word(ship, "A long look across the water. \"There's no sport in it,\" the voice says. \"Get yourselves home.\"")
        else:
            self.last_word(ship, "\"Mercy's extra,\" says the voice. \"Stand by to be boarded.\"")

    def hail_surrender(self, ship):
        if self.rng.random() < 0.75:
            ship.attributes.append("yielding")
            self.last_word(ship, "The colours come down, jerkily, with a good deal of swearing. Go alongside her when you like.")
        else:
            self.last_word(ship, "\"Come and take her!\"")
            ship.hail_memory["done_talking"] = True

    def hail_rob(self, ship):
        """Piracy. She gives in if you are frightening enough, and nobody forgets it either way."""
        odds = self.player_fleet_power() / max(0.01, self.strength_of(self.crowd_about(ship)))
        self.record_player_attack_on_npc(ship, "Your threats")
        self.dispatch_mission_trigger("provoke", {"name": ship.name, "ship_class": ship.ship_type, "faction": ship.faction})
        if self.conversation is not None:
            return
        if ship.role != "naval patrol" and self.rng.random() < clamp((odds - 1.2) * 0.4, 0.0, 0.85):
            good_id, count = ship.trade_good, 0
            if good_id in TRADE_GOODS_BY_ID:
                count = max(0, self.modify_event_cargo(good_id, ship.trade_cargo))
                ship.trade_cargo -= count
            purse = self.rng.randint(15, 60) + SHIP_CLASSES[ship.ship_type]["cost"] // 1200
            self.gold += purse
            takings = f"{purse:,} gold" + (f" and {count} {TRADE_GOODS_BY_ID[good_id]['name'].lower()}" if count else "")
            self.add_journal(f"Robbed {ship.name} at sea of {takings}. It will be remembered.")
            self.give_orders(ship, "flee", other=HOME)
            self.last_word(ship, f"They do it without a word. {takings.capitalize()} come across in a boat, and nobody in it will look at you.")
        else:
            self.last_word(ship, "\"You'll hang for that!\" says the trumpet, and her gun ports open.")

    def escort_replies(self, ship):
        everyone = len(self.ships_in_commission()) > 1
        doing = self.order_words(ship)
        replies = [] if not doing else [(f"Belay that ({doing}). Come back to me.", {"say": "order", "order": "resume"})]
        crippled = [vessel for vessel in (self, *self.fleet, *self.traffic_ships) if vessel is not ship and self.ship_is_disabled(vessel) and (vessel is self or self.vessel_is_friendly_to_player(vessel))]
        for vessel in crippled[:3]:
            words = "Come and get us moving again." if vessel is self else f"Go and help {vessel.name}. She's crippled."
            replies.append((words, {"say": "order", "order": "repair", "other": HOME if vessel is self else vessel.name}))
        enemy = min((pirate for pirate in self.pirates if not pirate.dead and not self.vessel_is_non_hostile_to_player(pirate)), key=lambda pirate: self.distance_between(pirate, ship), default=None)
        if enemy is not None and self.distance_between(enemy, ship) < 4000.0:
            replies.append((f"Go after {enemy.name}.", {"say": "order", "order": "attack", "other": enemy.name}))
        replies.append(("Make for a harbour, and wait for me there.", {"say": "where", "page": 0}))
        replies.append(("Keep a particular ship company.", {"say": "whom"}))
        replies.append(("Hold your position.", {"say": "order", "order": "hold"}))
        replies.append(("Get out of here, as fast as you can.", {"say": "order", "order": "flee"}))
        if everyone:
            replies.append(("Signal to all ships: scatter!", {"say": "order", "order": "scatter", "all_ships": True}))
            replies.append(("Signal to all ships: come back to me.", {"say": "order", "order": "resume", "all_ships": True}))
        return replies

    def ships_in_commission(self):
        return [escort for escort in self.fleet if escort.hull > 0 and not escort.parked_port and not self.is_moored(escort)]

    def hail_order(self, ship, order, other="", port="", all_ships=False):
        ships = self.ships_in_commission() if all_ships else [ship]
        for escort in ships:
            self.give_orders(escort, order, stops=[{"port": port}] if port else (), other=other, announce=not all_ships)
        if all_ships:
            self.toast_message(f"The signal is up, and {len(ships)} ships answer it.", 3.2)

    def hail_where(self, ship, page):
        ports = sorted(self.known_ports(), key=lambda port: math.hypot(port.x - ship.x, port.y - ship.y))
        shown = ports[page * PORTS_TO_OFFER:(page + 1) * PORTS_TO_OFFER]
        replies = [(f"{port.name}, {math.hypot(port.x - ship.x, port.y - ship.y) / LEAGUE:.0f} leagues off.", {"say": "order", "order": "sail_to", "port": port.name}) for port in shown]
        if (page + 1) * PORTS_TO_OFFER < len(ports):
            replies.append(("Somewhere further away.", {"say": "where", "page": page + 1}))
        self.say_to(ship, "\"Which harbour?\"", [*replies, ("Stay with me after all.", None)])

    def hail_whom(self, ship):
        near = sorted((other for other in (*self.fleet, *self.traffic_ships) if other is not ship and other.hull > 0 and not getattr(other, "parked_port", "")), key=lambda other: self.distance_between(other, ship))[:6]
        self.say_to(ship, "\"Which ship?\"", [*((f"{other.name}, the {other.ship_type.lower()}.", {"say": "order", "order": "follow", "other": other.name}) for other in near), ("Mine.", {"say": "order", "order": "resume"})])

    def ships_taking_orders(self):
        """The escort that is selected, or all of them if none is."""
        escort = self.selected_personal_escort()
        return [escort] if escort else self.active_escorts()

    def point_escorts_at(self, position):
        """Shift and click: go there, follow her, help her or attack her, whichever makes sense for what was clicked."""
        ships = self.ships_taking_orders()
        if not ships:
            self.toast_message("You have no escorts to send.", 2.8)
            return
        target = self.selectable_vessel_at_screen(position)
        port = self.simulation_port_at_screen(position) if target is None else None
        x, y = self.screen_to_world(*position)
        if target is self:
            order, details, words = "resume", {}, "coming back to you"
        elif target is not None:
            order = "repair" if self.ship_is_disabled(target) and self.vessel_is_non_hostile_to_player(target) else "follow" if self.vessel_is_non_hostile_to_player(target) else "attack"
            details = {"other": target.name}
            words = {"repair": "going to help", "follow": "keeping company with", "attack": "going after"}[order] + f" {target.name}"
        elif port is not None:
            order, details, words = "sail_to", {"stops": [{"port": port.name}]}, f"making for {port.name}"
        else:
            order, details, words = "sail_to", {"stops": [{"x": x, "y": y}]}, "making for the place you marked"
        sent = [ship for ship in ships if ship is not target and self.give_orders(ship, order, **details)]
        if sent:
            self.toast_message(f"{sent[0].name if len(sent) == 1 else f'{len(sent)} escorts'}: {words}.", 3.2)

    def signal_escorts(self, order):
        ships = self.ships_taking_orders()
        for ship in ships:
            self.give_orders(ship, order)
        if ships:
            who = ships[0].name if len(ships) == 1 else "All escorts"
            self.toast_message(f"{who}: {'scatter!' if order == 'scatter' else 'run for it!'}", 3.0)
