"""Commands: the ONLY mutation API used by the UI and the AI.

Every command validates first and raises CommandError before mutating
anything, so a rejected command never changes state.
"""

from __future__ import annotations

from dataclasses import dataclass

from dominion import config
from dominion.core.entities import ProductionItem, Unit


class CommandError(Exception):
    pass


@dataclass
class Command:
    faction_id: str = ""

    def apply(self, state) -> dict:  # pragma: no cover - interface
        raise NotImplementedError


VISION_COMMANDS = {"MoveUnit", "Attack", "FoundCity", "RazeCity", "Pillage",
                   "ImproveTile", "UpgradeUnit"}


def execute_command(state, command) -> dict:
    """Validate + apply a command, log it, and refresh vision when needed."""
    if state.game_over:
        raise CommandError("the game is over")
    result = command.apply(state)
    state.command_log.append({
        "type": type(command).__name__,
        "faction": command.faction_id,
        "result": result,
        "turn": state.turn,
    })
    if len(state.command_log) > config.COMMAND_LOG_LIMIT:
        del state.command_log[: len(state.command_log) - config.COMMAND_LOG_LIMIT]
    if type(command).__name__ in VISION_COMMANDS:
        from dominion.core.vision import recompute_vision
        if command.faction_id in state.visions:
            recompute_vision(state, command.faction_id)
    return result


# --------------------------------------------------------------- helpers ----

def _faction(state, faction_id: str):
    faction = state.factions.get(faction_id)
    if faction is None:
        raise CommandError(f"unknown faction '{faction_id}'")
    return faction


def _unit(state, unit_id: int, faction_id: str) -> Unit:
    unit = state.units.get(unit_id)
    if unit is None:
        raise CommandError("no such unit")
    if unit.faction_id != faction_id:
        raise CommandError("unit belongs to another faction")
    return unit


def _city(state, city_id: int, faction_id: str):
    city = state.cities.get(city_id)
    if city is None:
        raise CommandError("no such city")
    if city.faction_id != faction_id:
        raise CommandError("city belongs to another faction")
    return city


def _require_active_game(state) -> None:
    if state.game_over:
        raise CommandError("the game is over")


# --------------------------------------------------------------- movement ----

@dataclass
class MoveUnit(Command):
    unit_id: int = 0
    x: int = 0
    y: int = 0

    def apply(self, state) -> dict:
        unit = _unit(state, self.unit_id, self.faction_id)
        if unit.mp <= 0:
            raise CommandError("unit has no movement left")
        if not state.terrain.in_bounds(self.x, self.y):
            raise CommandError("destination is off the map")
        if (unit.x, unit.y) == (self.x, self.y):
            raise CommandError("unit is already there")
        from dominion.core import pathfinding
        options = pathfinding.reachable_tiles(state, unit)
        if (self.x, self.y) not in options:
            raise CommandError("destination is out of reach")
        cost = options[(self.x, self.y)]
        from_tile = state.terrain.get(unit.x, unit.y)
        to_tile = state.terrain.get(self.x, self.y)
        unit.x, unit.y = self.x, self.y
        unit.mp -= cost
        if config.RIVER_MOVE_COST_ALL_MP and (from_tile.river or to_tile.river):
            unit.mp = 0.0
        from dominion.core import pathfinding as pf
        if pf._in_zoc(state, unit, unit.x, unit.y) and \
                not pf._has_own_road(state, unit, unit.x, unit.y):
            unit.mp = 0.0
        _update_embark(state, unit, to_tile)
        state.path_cache.clear()
        _loot_ruin(state, unit)
        from dominion.core.barbarians import check_camp_clearing
        check_camp_clearing(state, unit)
        return {"x": unit.x, "y": unit.y, "mp": unit.mp}


def _update_embark(state, unit: Unit, tile) -> None:
    spec = state.content.units[unit.unit_type]
    if spec["domain"] == "sea":
        unit.embarked = False
        return
    if tile.is_water:
        unit.embarked = True
    else:
        unit.embarked = False


RUIN_REWARD_KINDS = ("gold", "science", "culture", "unit", "pop", "heal", "tech")


def _loot_ruin(state, unit: Unit) -> None:
    pos = (unit.x, unit.y)
    if pos not in state.ruins:
        return
    state.ruins.discard(pos)
    faction = state.factions[unit.faction_id]
    total = sum(r.get("weight", 1) for r in config.RUIN_REWARDS)
    roll = state.rng.randbelow(total)
    reward = config.RUIN_REWARDS[len(config.RUIN_REWARDS) - 1]
    for candidate in config.RUIN_REWARDS:
        if roll < candidate.get("weight", 1):
            reward = candidate
            break
        roll -= int(candidate.get("weight", 1))
    kind = reward["kind"]
    if kind == "gold":
        faction.gold += reward["amount"]
        state.add_log(f"Ruins yield {reward['amount']} gold.")
    elif kind == "science":
        faction.science_stored += reward["amount"]
        state.add_log(f"Ruins yield {reward['amount']} science.")
    elif kind == "culture":
        faction.culture_total += reward["amount"]
        state.add_log(f"Ruins yield {reward['amount']} culture.")
    elif kind == "unit" and reward.get("unit_type") in state.content.units:
        state.spawn_unit(reward["unit_type"], faction.id, unit.x, unit.y)
        state.add_log("Survivors join your cause from the ruins.")
    elif kind == "pop":
        cities = state.faction_cities(faction.id)
        if cities:
            cities[0].pop += reward["amount"]
        state.add_log("Refugees settle in your capital.")
    elif kind == "heal":
        unit.hp = min(unit.max_hp, unit.hp + reward["amount"])
        state.add_log("Ancient medicine restores the unit.")
    elif kind == "tech":
        from dominion.core.research import available_techs
        available = available_techs(state, faction)
        cheap = [t for t in available
                 if int(state.content.techs[t]["era"])
                 <= _era_of(state, faction) + config.RUIN_TECH_TIER_WINDOW]
        if cheap:
            faction.techs.append(cheap[0])
            state.add_log(f"The ruins reveal {cheap[0].replace('_', ' ')}.")
        else:
            faction.gold += 40
            state.add_log("The ruins yield 40 gold instead.")
    state.bus.publish("RuinLooted", {"unit_id": unit.id, "kind": kind})


def _era_of(state, faction) -> int:
    from dominion.core.research import current_era
    return current_era(state, faction)


# ---------------------------------------------------------------- combat ----

@dataclass
class Attack(Command):
    attacker_id: int = 0
    target_x: int = 0
    target_y: int = 0

    def apply(self, state) -> dict:
        attacker = _unit(state, self.attacker_id, self.faction_id)
        from dominion.core import combat
        ok, reason = combat.unit_can_attack(state, attacker)
        if not ok:
            raise CommandError(reason)
        if not state.terrain.in_bounds(self.target_x, self.target_y):
            raise CommandError("target is off the map")
        spec = state.content.units[attacker.unit_type]
        distance = max(abs(attacker.x - self.target_x),
                       abs(attacker.y - self.target_y))
        max_range = int(spec["range"]) if spec["unit_class"] == "ranged" else 1
        if distance > max_range:
            raise CommandError("target is out of range")
        target_units = [u for u in state.units_at(self.target_x, self.target_y)
                        if u.faction_id != attacker.faction_id]
        city = state.city_at(self.target_x, self.target_y)
        if city is not None and city.faction_id == attacker.faction_id:
            raise CommandError("cannot attack your own city")
        if city is None and not target_units:
            raise CommandError("no target there")
        target_faction = city.faction_id if city is not None \
            else target_units[0].faction_id
        if target_faction != config.BARBARIAN_FACTION_ID and \
                not state.is_at_war(attacker.faction_id, target_faction):
            raise CommandError("you must declare war first")
        if city is not None and distance > 1 and spec["unit_class"] != "ranged":
            raise CommandError("target is out of range")
        result = combat.resolve_attack(state, attacker,
                                       (self.target_x, self.target_y))
        if city is not None:
            city.attacked_this_turn = True
        state.path_cache.clear()
        return result


# ----------------------------------------------------------------- cities ----

@dataclass
class FoundCity(Command):
    unit_id: int = 0

    def apply(self, state) -> dict:
        unit = _unit(state, self.unit_id, self.faction_id)
        spec = state.content.units[unit.unit_type]
        if "found_city" not in spec.get("abilities", []):
            raise CommandError("only settlers can found cities")
        tile = state.terrain.get(unit.x, unit.y)
        if not tile.is_land or not tile.passable or tile.terrain == "mountains":
            raise CommandError("cannot found a city here")
        for city in state.cities.values():
            if max(abs(city.x - unit.x), abs(city.y - unit.y)) < \
                    config.MIN_CITY_DISTANCE:
                raise CommandError("too close to an existing city")
        for nx, ny in state.terrain.neighbors(unit.x, unit.y, True):
            owner = state.tile_owner(nx, ny)
            if owner is not None and owner != self.faction_id:
                raise CommandError("too close to foreign territory")
        faction = _faction(state, self.faction_id)
        name_idx = faction.city_name_idx % max(1, len(faction.city_names))
        name = faction.city_names[name_idx] if faction.city_names \
            else f"{faction.name} {state.next_city_id}"
        faction.city_name_idx += 1
        city_id = state.next_city_id
        state.next_city_id += 1
        city = _new_city(state, city_id, name, faction.id, unit.x, unit.y)
        state.units.pop(unit.id, None)
        state.add_log(f"{faction.name} founds {name}.")
        state.bus.publish("CityFounded", {"city_id": city.id,
                                          "faction": faction.id})
        return {"city_id": city.id, "name": name}


def _new_city(state, city_id: int, name: str, faction_id: str, x: int, y: int):
    from dominion.core.entities import City
    city = City(id=city_id, name=name, faction_id=faction_id, x=x, y=y,
                is_capital=False, founded_turn=state.turn)
    city.territory = [(x, y)] + list(state.terrain.neighbors(x, y, True))
    state.cities[city_id] = city
    return city


@dataclass
class SetProduction(Command):
    city_id: int = 0
    kind: str = "unit"
    item_id: str = ""
    replace: bool = True

    def apply(self, state) -> dict:
        city = _city(state, self.city_id, self.faction_id)
        faction = _faction(state, self.faction_id)
        from dominion.core.economy import can_produce
        ok, reason = can_produce(state, faction, self.kind, self.item_id,
                                 city=city)
        if not ok:
            raise CommandError(reason)
        if self.kind == "unit":
            cost = float(state.content.units[self.item_id]["cost"])
        elif self.kind == "building":
            cost = float(state.content.buildings[self.item_id]["cost"])
        elif self.kind == "wonder":
            cost = float(state.content.wonders[self.item_id]["cost"])
        else:
            raise CommandError("unknown production kind")
        item = ProductionItem(kind=self.kind, item_id=self.item_id,
                              progress=0.0, cost=cost)
        if self.replace:
            city.queue = [item]
        else:
            city.queue.append(item)
        return {"queue": [q.item_id for q in city.queue]}


@dataclass
class BuyProduction(Command):
    city_id: int = 0

    def apply(self, state) -> dict:
        city = _city(state, self.city_id, self.faction_id)
        faction = _faction(state, self.faction_id)
        if not city.queue:
            raise CommandError("the production queue is empty")
        item = city.queue[0]
        if item.kind == "wonder":
            raise CommandError("Wonders cannot be rushed")
        from dominion.core.economy import can_produce, complete_production, \
            rush_buy_cost
        ok, reason = can_produce(state, faction, item.kind, item.item_id,
                                 city=city)
        if not ok:
            raise CommandError(reason)
        cost = rush_buy_cost(state, city, item.cost - item.progress)
        if faction.gold < cost:
            raise CommandError("not enough gold")
        faction.gold -= cost
        city.rush_buys_this_turn += 1
        item.progress = item.cost
        completed = complete_production(state, city)
        return {"cost": cost, "completed": completed}


@dataclass
class AssignTile(Command):
    city_id: int = 0
    x: int = 0
    y: int = 0
    worked: bool = True

    def apply(self, state) -> dict:
        city = _city(state, self.city_id, self.faction_id)
        if not state.terrain.in_bounds(self.x, self.y):
            raise CommandError("tile is off the map")
        if (self.x, self.y) not in city.territory:
            raise CommandError("tile is outside the city's territory")
        if self.worked and (self.x, self.y) not in city.manual_tiles:
            if len(city.manual_tiles) >= city.pop:
                raise CommandError("no free citizens to work that tile")
            city.manual_tiles.append((self.x, self.y))
        elif not self.worked and (self.x, self.y) in city.manual_tiles:
            city.manual_tiles.remove((self.x, self.y))
        return {"manual_tiles": [[x, y] for x, y in city.manual_tiles]}


@dataclass
class RazeCity(Command):
    city_id: int = 0

    def apply(self, state) -> dict:
        city = _city(state, self.city_id, self.faction_id)
        if city.is_capital:
            raise CommandError("capitals cannot be razed")
        for pos in city.territory:
            if state.improvements.get(pos):
                state.improvements.pop(pos, None)
        state.cities.pop(city.id, None)
        state.add_log(f"{city.name} is razed to the ground.")
        from dominion.core.victory import check_elimination
        check_elimination(state, city.faction_id)
        return {"razed": city.name}


# ------------------------------------------------------------------ units ----

@dataclass
class Fortify(Command):
    unit_id: int = 0

    def apply(self, state) -> dict:
        unit = _unit(state, self.unit_id, self.faction_id)
        unit.fortified_turns += 1
        unit.sentry = False
        return {"fortified_turns": unit.fortified_turns}


@dataclass
class Sentry(Command):
    unit_id: int = 0

    def apply(self, state) -> dict:
        unit = _unit(state, self.unit_id, self.faction_id)
        unit.sentry = True
        unit.fortified_turns = 0
        return {"sentry": True}


@dataclass
class WakeUnit(Command):
    unit_id: int = 0

    def apply(self, state) -> dict:
        unit = _unit(state, self.unit_id, self.faction_id)
        unit.sentry = False
        unit.fortified_turns = 0
        return {"sentry": False}


@dataclass
class HealUnit(Command):
    unit_id: int = 0

    def apply(self, state) -> dict:
        unit = _unit(state, self.unit_id, self.faction_id)
        heal = 10 + int(_promo_mod(state, unit, "healing"))
        unit.hp = min(unit.max_hp, unit.hp + heal)
        unit.mp = 0.0
        unit.fortified_turns = 0
        return {"hp": unit.hp}


def _promo_mod(state, unit: Unit, key: str) -> float:
    total = 0.0
    for promo_id in unit.promotions:
        for promo in config.PROMOTIONS:
            if promo["id"] == promo_id:
                total += float(promo["modifiers"].get(key, 0.0))
    return total


@dataclass
class Pillage(Command):
    unit_id: int = 0

    def apply(self, state) -> dict:
        unit = _unit(state, self.unit_id, self.faction_id)
        spec = state.content.units[unit.unit_type]
        if spec["unit_class"] in ("civilian",):
            raise CommandError("Civilian units cannot pillage")
        pos = (unit.x, unit.y)
        improvement = state.improvements.get(pos)
        if improvement is None:
            raise CommandError("nothing to pillage here")
        owner = state.tile_owner(*pos)
        if owner == self.faction_id:
            raise CommandError("cannot pillage your own improvements")
        state.improvements.pop(pos, None)
        state.factions[self.faction_id].gold += 10
        unit.mp = 0.0
        state.add_log(f"Improvement {improvement} pillaged.")
        return {"pillage": improvement}


@dataclass
class ImproveTile(Command):
    unit_id: int = 0
    improvement: str = ""

    def apply(self, state) -> dict:
        unit = _unit(state, self.unit_id, self.faction_id)
        spec = state.content.units[unit.unit_type]
        if "improve" not in spec.get("abilities", []):
            raise CommandError("only workers can build improvements")
        if unit.worker_task:
            raise CommandError("already building an improvement")
        imp = config.IMPROVEMENTS.get(self.improvement)
        if imp is None:
            raise CommandError("unknown improvement")
        faction = _faction(state, self.faction_id)
        tech = imp.get("tech")
        if tech and tech not in faction.techs:
            raise CommandError("requires technology")
        tile = state.terrain.get(unit.x, unit.y)
        if tile.terrain in config.WATER_TERRAINS:
            raise CommandError("cannot improve water")
        allowed = imp.get("terrains")
        if allowed is not None and tile.terrain not in allowed:
            raise CommandError(f"{imp['name']} cannot be built on {tile.terrain}")
        resource = imp.get("resource")
        if resource is not None and tile.resource != resource:
            raise CommandError(f"{imp['name']} requires {resource}")
        unit.worker_task = self.improvement
        unit.worker_turns_left = int(imp["turns"])
        unit.mp = 0.0
        return {"improvement": self.improvement,
                "turns_left": unit.worker_turns_left}


@dataclass
class UpgradeUnit(Command):
    unit_id: int = 0

    def apply(self, state) -> dict:
        unit = _unit(state, self.unit_id, self.faction_id)
        spec = state.content.units[unit.unit_type]
        target = spec.get("upgrade_to")
        if not target:
            raise CommandError("unit cannot be upgraded")
        new_spec = state.content.units[target]
        faction = _faction(state, self.faction_id)
        tech = new_spec.get("tech")
        if tech and tech not in faction.techs:
            raise CommandError("requires technology")
        cost = max(0, int(new_spec["cost"]) - int(spec["cost"]))
        if faction.gold < cost:
            raise CommandError("not enough gold to upgrade")
        faction.gold -= cost
        unit.unit_type = target
        unit.max_hp = int(new_spec["max_hp"])
        unit.hp = min(unit.hp, unit.max_hp)
        unit.max_mp = float(new_spec["move"])
        state.add_log(f"Unit upgraded to {new_spec['name']}.")
        return {"unit_type": target, "cost": cost}


@dataclass
class ChoosePromotion(Command):
    unit_id: int = 0
    promotion: str = ""

    def apply(self, state) -> dict:
        unit = _unit(state, self.unit_id, self.faction_id)
        from dominion.core.combat import apply_promotion
        if not apply_promotion(unit, self.promotion):
            raise CommandError("promotion not available")
        state.add_log(f"Unit gains {self.promotion.replace('_', ' ')}.")
        return {"promotions": list(unit.promotions)}


@dataclass
class SetGoto(Command):
    unit_id: int = 0
    x: int = 0
    y: int = 0

    def apply(self, state) -> dict:
        unit = _unit(state, self.unit_id, self.faction_id)
        if not state.terrain.in_bounds(self.x, self.y):
            raise CommandError("destination is off the map")
        unit.goto_target = (self.x, self.y)
        return {"goto": [self.x, self.y]}


# ---------------------------------------------------------------- research ----

@dataclass
class SetResearch(Command):
    tech_id: str = ""

    def apply(self, state) -> dict:
        faction = _faction(state, self.faction_id)
        from dominion.core.research import available_techs
        if self.tech_id not in state.content.techs:
            raise CommandError(f"unknown technology '{self.tech_id}'")
        if self.tech_id in faction.techs:
            raise CommandError("technology already known")
        if self.tech_id not in available_techs(state, faction):
            raise CommandError("prerequisites not met")
        faction.current_tech = self.tech_id
        return {"tech": self.tech_id}


# -------------------------------------------------------------- diplomacy ----

@dataclass
class DeclareWar(Command):
    target: str = ""

    def apply(self, state) -> dict:
        faction = _faction(state, self.faction_id)
        target = _faction(state, self.target)
        if target.is_barbarian:
            raise CommandError("barbarians are always at war with you")
        rel = state.get_relation(faction.id, target.id)
        if rel.state == "war":
            raise CommandError("already at war")
        from dominion.core.diplomacy import declare_war
        declare_war(state, faction, target)
        return {"war": True}


@dataclass
class ProposePeace(Command):
    target: str = ""

    def apply(self, state) -> dict:
        faction = _faction(state, self.faction_id)
        target = _faction(state, self.target)
        rel = state.get_relation(faction.id, target.id)
        if rel.state != "war":
            raise CommandError("not at war")
        from dominion.core.diplomacy import ai_considers_peace, make_peace
        accepted, reason = ai_considers_peace(state, target, faction)
        if accepted:
            make_peace(state, target, faction)
            return {"accepted": True, "reason": reason}
        rel.adjust(-2, f"rejected peace: {reason}")
        return {"accepted": False, "reason": reason}


@dataclass
class ProposeTreaty(Command):
    target: str = ""
    kind: str = "open_borders"

    def apply(self, state) -> dict:
        faction = _faction(state, self.faction_id)
        target = _faction(state, self.target)
        rel = state.get_relation(faction.id, target.id)
        rel.met = True
        if rel.state == "war":
            raise CommandError("cannot treaty while at war")
        from dominion.core.diplomacy import ai_considers_alliance, \
            form_alliance, set_open_borders
        if self.kind == "open_borders":
            accept = rel.score >= 0 or target.is_human
            if accept:
                set_open_borders(state, faction.id, target.id, True)
                return {"accepted": True, "kind": "open_borders"}
            return {"accepted": False, "reason": "our borders stay closed"}
        if self.kind == "alliance":
            accepted, reason = ai_considers_alliance(state, target, faction)
            if accepted:
                form_alliance(state, faction.id, target.id)
                return {"accepted": True, "kind": "alliance"}
            return {"accepted": False, "reason": reason}
        raise CommandError("unknown treaty kind")


@dataclass
class TradeTech(Command):
    target: str = ""
    tech_id: str = ""

    def apply(self, state) -> dict:
        faction = _faction(state, self.faction_id)
        target = _faction(state, self.target)
        from dominion.core.diplomacy import TECH_TRADE_GOLD_PER_COST  # noqa
        from dominion.core import research
        ok, reason = research.can_trade_tech(state, target, faction, self.tech_id)
        if not ok:
            raise CommandError(reason)
        cost = int(state.content.techs[self.tech_id]["cost"]
                   * config.TECH_TRADE_GOLD_PER_COST)
        if faction.gold < cost:
            raise CommandError("not enough gold")
        rel = state.get_relation(faction.id, target.id)
        era = int(state.content.techs[self.tech_id]["era"])
        rel.techs_traded[str(era)] = rel.techs_traded.get(str(era), 0) + 1
        faction.gold -= cost
        target.gold += cost
        faction.techs.append(self.tech_id)
        rel.adjust(config.RELATION_TRADE_BONUS * 3, "technology trade")
        state.add_log(f"{faction.name} buys {self.tech_id} from "
                      f"{target.name} for {cost} gold.")
        return {"tech": self.tech_id, "cost": cost}


@dataclass
class DemandTribute(Command):
    target: str = ""
    amount: int = 0

    def apply(self, state) -> dict:
        faction = _faction(state, self.faction_id)
        target = _faction(state, self.target)
        if self.amount <= 0:
            raise CommandError("tribute must be positive")
        from dominion.core.diplomacy import demand_tribute
        return demand_tribute(state, faction.id, target.id, self.amount)


@dataclass
class Denounce(Command):
    target: str = ""

    def apply(self, state) -> dict:
        faction = _faction(state, self.faction_id)
        target = _faction(state, self.target)
        from dominion.core.diplomacy import denounce
        denounce(state, faction.id, target.id)
        return {"denounced": target.id}


# ------------------------------------------------------------------ events ----

@dataclass
class ResolveEvent(Command):
    choice_index: int = 0

    def apply(self, state) -> dict:
        if not state.pending_event:
            raise CommandError("no event pending")
        if state.pending_event.get("faction_id") != self.faction_id:
            raise CommandError("the event belongs to another faction")
        from dominion.core.random_events import resolve_pending_event
        return resolve_pending_event(state, self.choice_index)


# ------------------------------------------------------------ turn pieces ----

@dataclass
class BeginFactionTurn(Command):
    def apply(self, state) -> dict:
        from dominion.core.turn import begin_faction_turn
        begin_faction_turn(state, self.faction_id)
        return {"faction": self.faction_id}


@dataclass
class EndFactionTurn(Command):
    def apply(self, state) -> dict:
        from dominion.core.turn import end_faction_turn
        end_faction_turn(state, self.faction_id)
        return {"faction": self.faction_id}
