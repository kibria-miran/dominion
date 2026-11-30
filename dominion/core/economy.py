"""City yields, production, upkeep, growth, happiness, and modifiers."""

from __future__ import annotations

from typing import Optional

from dominion import config
from dominion.core.entities import City, Faction

PROD_ALIASES = {"production_bonus": "prod_bonus"}
YIELD_KEYS = ("food", "prod", "gold", "science", "culture")


def tech_mod_total(state, faction: Faction, key: str) -> float:
    """Sum a faction-wide modifier across all researched techs."""
    total = 0.0
    for tech_id in faction.techs:
        tech = state.content.techs.get(tech_id, {})
        mods = tech.get("modifiers", {})
        for name, value in mods.items():
            if PROD_ALIASES.get(name, name) == key:
                total += float(value)
    for promo_id in getattr(faction, "promotions", []) or []:
        pass
    return total


def building_effect(state, city: City, key: str) -> float:
    total = 0.0
    for item_id in list(city.buildings) + list(city.wonders):
        for table in (state.content.buildings, state.content.wonders):
            entry = table.get(item_id)
            if entry:
                total += float(entry.get("effects", {}).get(key, 0.0))
    return total


def city_happiness(state, city: City) -> float:
    faction = state.factions[city.faction_id]
    weariness = sum(faction.war_weariness.values())
    luxuries = config.HAPPINESS_LUXURIES_BASE + building_effect(state, city,
                                                                "happiness")
    score = (config.HAPPINESS_CITY_COUNT_WEIGHT
             * (len(state.faction_cities(faction.id)) - 1)
             + config.HAPPINESS_POP_WEIGHT * city.pop
             + config.HAPPINESS_WAR_WEARINESS_WEIGHT * weariness
             - luxuries)
    return max(config.HAPPINESS_CLAMPI[0],
               min(config.HAPPINESS_CLAMPI[1], score))


def _worked_tiles(state, city: City) -> list:
    territory = set(city.territory)
    manual = set(city.manual_tiles)
    pop = city.pop
    chosen = [state.terrain.get(x, y) for x, y in manual
              if (x, y) in territory and (x, y) != (city.x, city.y)][:pop]
    auto_pop = pop - len(chosen)
    if auto_pop > 0:
        ranked = _rank_tiles(state, city)
        for pos in ranked:
            if len(chosen) >= pop:
                break
            if pos in {(c.x, c.y) for c in chosen}:
                continue
            if pos == (city.x, city.y):
                continue
            if pos in territory and pos not in {(c.x, c.y) for c in chosen}:
                chosen.append(state.terrain.get(*pos))
    return chosen


def _rank_tiles(state, city: City) -> list[tuple[int, int]]:
    def value(pos):
        tile = state.terrain.get(*pos)
        food, prod, gold = tile.yields()
        return (food * 2.0 + prod * 1.5 + gold, -pos[0], -pos[1])
    return sorted(city.territory, key=value, reverse=True)


def city_yields(state, city: City) -> dict[str, float]:
    faction = state.factions[city.faction_id]
    food = float(config.CITY_CENTER_YIELDS["food"])
    prod = float(config.CITY_CENTER_YIELDS["prod"])
    gold = float(config.CITY_CENTER_YIELDS["gold"])
    science = float(config.CITY_CENTER_YIELDS["science"])
    culture = float(config.CITY_CENTER_YIELDS["culture"])

    for tile in _worked_tiles(state, city):
        tf, tp, tg = tile.yields()
        food += tf
        prod += tp
        gold += tg

    if city.pop >= 1:
        food += max(0, city.pop - 1) * 0.5
        science += config.CITY_SCIENCE_PER_POP * city.pop
        gold += config.CITY_YIELD_PER_POP["gold"] * city.pop
        culture += config.CITY_YIELD_PER_POP["culture"] * city.pop
        prod += config.CITY_YIELD_PER_POP["prod"] * city.pop

    food += building_effect(state, city, "food")
    prod += building_effect(state, city, "prod")
    gold += building_effect(state, city, "gold")
    science += building_effect(state, city, "science")
    culture += building_effect(state, city, "culture")

    if state.terrain.get(city.x, city.y).river:
        food += 1

    food *= 1.0 + tech_mod_total(state, faction, "food_bonus") \
        + tech_mod_total(state, faction, "growth_bonus")
    prod *= 1.0 + tech_mod_total(state, faction, "prod_bonus")
    gold *= 1.0 + tech_mod_total(state, faction, "gold_bonus")
    science *= 1.0 + tech_mod_total(state, faction, "science_bonus")
    culture *= 1.0 + tech_mod_total(state, faction, "culture_bonus")

    happiness = city.happiness or city_happiness(state, city)
    if happiness < 0:
        penalty = 1.0 - config.UNHAPPY_OUTPUT_PENALTY
        prod *= penalty
        gold *= penalty
        science *= penalty

    if not faction.is_human and not faction.is_barbarian:
        mult = config.DIFFICULTY_SETTINGS.get(state.difficulty, {}) \
            .get("yield_mult", 1.0)
        prod *= mult
        gold *= mult
        science *= mult

    return {"food": round(food, 3), "prod": round(prod, 3),
            "gold": round(gold, 3), "science": round(science, 3),
            "culture": round(culture, 3)}


def growth_threshold(city: City) -> float:
    return config.CITY_FOOD_BASE * (city.pop ** config.CITY_FOOD_GROWTH_EXP)


def unit_upkeep(state, faction: Faction) -> float:
    total = 0.0
    for unit in state.faction_units(faction.id):
        spec = state.content.units[unit.unit_type]
        total += float(spec["upkeep"])
    return total


def building_upkeep(state, faction: Faction) -> float:
    total = 0.0
    for city in state.faction_cities(faction.id):
        for item_id in city.buildings:
            spec = state.content.buildings.get(item_id, {})
            total += float(spec.get("upkeep", config.BUILDING_UPKEEP_DEFAULT))
    return total


def faction_income(state, faction: Faction) -> dict[str, float]:
    gold = 0.0
    science = 0.0
    culture = 0.0
    for city in state.faction_cities(faction.id):
        yields = city_yields(state, city)
        gold += yields["gold"]
        science += yields["science"]
        culture += yields["culture"]
    gold += config.GOLD_PER_POP_TAX * sum(c.pop for c in
                                          state.faction_cities(faction.id))
    gold += faction_income_trade(state, faction)
    gold -= unit_upkeep(state, faction) + building_upkeep(state, faction)
    return {"gold": gold, "science": science, "culture": culture}


def trade_routes(state, faction: Faction) -> list[dict]:
    """Simple trade routes between own cities connected by owned roads/harbors."""
    cities = state.faction_cities(faction.id)
    if len(cities) < 2:
        return []
    owned_roads = {pos for pos, name in state.improvements.items()
                   if name in ("road",) and state.tile_owner(*pos) == faction.id}
    routes: list[dict] = []
    used: set[int] = set()
    for i, a in enumerate(cities):
        if a.id in used or len([r for r in routes if r["from"] == a.id]) \
                >= config.TRADE_ROUTE_MAX_PER_CITY:
            continue
        for b in cities[i + 1:]:
            if b.id in used:
                continue
            connected = _connected_by_roads(state, a, b, owned_roads)
            if not connected and not (_is_coastal(state, a) and _is_coastal(state, b)):
                continue
            distance = max(abs(a.x - b.x), abs(a.y - b.y))
            gold = (config.TRADE_ROUTE_BASE_GOLD
                    + distance * config.TRADE_ROUTE_GOLD_PER_DISTANCE
                    + (a.pop + b.pop) * config.TRADE_ROUTE_POP_SCALE)
            routes.append({"from": a.id, "to": b.id, "gold": round(gold, 2)})
            used.add(a.id)
            used.add(b.id)
            break
    return routes[: config.TRADE_ROUTE_MAX_PER_CITY * len(cities)]


def faction_income_trade(state, faction: Faction) -> float:
    return sum(r["gold"] for r in trade_routes(state, faction))


def _is_coastal(state, city: City) -> bool:
    return any(state.terrain.get(x, y).is_water
               for x, y in state.terrain.neighbors(city.x, city.y, True))


def _connected_by_roads(state, a: City, b: City, owned_roads: set) -> bool:
    stack = [(a.x, a.y)]
    seen = set()
    goal = (b.x, b.y)
    while stack:
        cur = stack.pop()
        if cur == goal:
            return True
        if cur in seen:
            continue
        seen.add(cur)
        for nx, ny in state.terrain.neighbors(cur[0], cur[1], True):
            if (nx, ny) in owned_roads and (nx, ny) not in seen:
                stack.append((nx, ny))
    return False


def disband_weakest_unit(state, faction: Faction) -> Optional[object]:
    """Negative gold disbands units, oldest-weakest first."""
    units = state.faction_units(faction.id)
    if not units:
        return None
    candidates = [u for u in units
                  if state.content.units[u.unit_type]["unit_class"] != "civilian"]
    if not candidates:
        candidates = units
    weakest = min(candidates, key=lambda u: (u.created_turn,
                                             state.content.units[u.unit_type]["attack"]
                                             + state.content.units[u.unit_type]["defense"],
                                             u.id))
    state.units.pop(weakest.id, None)
    state.add_log(f"{faction.name} disbands the {weakest.unit_type} "
                  "(treasury empty).")
    return weakest


def tech_cost(state, faction: Faction, tech_id: str) -> float:
    tech = state.content.techs[tech_id]
    era_mult = config.ERA_SCIENCE_MULTIPLIERS[tech["era"] - 1]
    cities = max(1, len(state.faction_cities(faction.id)))
    sprawl = 1.0 + config.SCIENCE_CITY_PENALTY * (cities - 1)
    return float(tech["cost"]) * era_mult * sprawl


def apply_difficulty_combat(state, faction: Faction, strength: float) -> float:
    if faction.is_human or faction.is_barbarian:
        return strength
    mult = config.DIFFICULTY_SETTINGS.get(state.difficulty, {}) \
        .get("combat_mult", 1.0)
    return strength * mult


def rush_buy_cost(state, city: City, remaining: float) -> float:
    cost = max(config.RUSH_BUY_MIN_GOLD, remaining * config.RUSH_BUY_GOLD_PER_HAMMER)
    for _ in range(city.rush_buys_this_turn):
        cost *= config.RUSH_BUY_DOUBLING
    return int(round(cost))


def can_produce(state, faction: Faction, kind: str, item_id: str,
                city: Optional[City] = None) -> tuple[bool, str]:
    """Validate that a faction (optionally a specific city) may produce item."""
    if kind == "unit":
        spec = state.content.units.get(item_id)
        if spec is None:
            return False, "unknown unit"
        tech = spec.get("tech")
        if tech and tech not in faction.techs:
            return False, "requires technology"
        resource = spec.get("resource")
        if resource and not faction_has_resource(state, faction, resource):
            return False, f"requires resource {resource}"
        return True, ""
    if kind == "building":
        spec = state.content.buildings.get(item_id)
        if spec is None:
            return False, "unknown building"
        tech = spec.get("tech")
        if tech and tech not in faction.techs:
            return False, "requires technology"
        if city is not None and item_id in city.buildings:
            return False, "building already exists in this city"
        return True, ""
    if kind == "wonder":
        spec = state.content.wonders.get(item_id)
        if spec is None:
            return False, "unknown wonder"
        tech = spec.get("tech")
        if tech and tech not in faction.techs:
            return False, "requires technology"
        for other in state.cities.values():
            if item_id in other.wonders:
                return False, "wonder already built elsewhere"
        if city is not None and item_id in city.wonders:
            return False, "wonder already built here"
        return True, ""
    return False, "unknown production kind"


def faction_has_resource(state, faction: Faction, resource: str) -> bool:
    for city in state.faction_cities(faction.id):
        for pos in city.territory:
            tile = state.terrain.get(*pos)
            if tile.resource == resource:
                improvement = config.IMPROVEMENTS.get("well")
                if resource in ("iron", "horses", "oil"):
                    required = ("mine" if resource == "iron"
                                else "pasture" if resource == "horses" else "well")
                    if state.improvements.get(pos) != required:
                        continue
                return True
    return False


def complete_production(state, city: City) -> Optional[dict]:
    """Finish the first queue item if enough progress; returns completion info."""
    if not city.queue:
        return None
    item = city.queue[0]
    if item.progress < item.cost:
        return None
    city.queue.pop(0)
    if item.kind == "unit":
        unit = state.spawn_unit(item.item_id, city.faction_id, city.x, city.y)
        state.add_log(f"{city.name} trains a {item.item_id}.")
        return {"kind": "unit", "unit_id": unit.id}
    if item.kind == "building":
        city.buildings.append(item.item_id)
        state.add_log(f"{city.name} completes {item.item_id.replace('_', ' ')}.")
        return {"kind": "building", "item_id": item.item_id}
    if item.kind == "wonder":
        city.wonders.append(item.item_id)
        effect = float(state.content.wonders.get(item.item_id, {})
                       .get("effects", {}).get("science_win", 0.0))
        if effect > 0:
            state.factions[city.faction_id].science_project_done = True
            state.add_log(f"{state.factions[city.faction_id].name} "
                          f"completes the great science project!")
        state.bus.publish("WonderCompleted", {"city_id": city.id,
                                              "wonder": item.item_id})
        state.add_log(f"{city.name} completes the {item.item_id.replace('_', ' ')}!")
        return {"kind": "wonder", "item_id": item.item_id}
    return None


def fail_wonder_competitions(state, faction: Faction, wonder_id: str) -> None:
    """When a wonder completes, competing queues fail with consolation gold."""
    consolation = config.WONDER_FAIL_GOLD_FRAC
    for city in state.faction_cities(faction.id):
        for i, item in enumerate(city.queue):
            if item.kind == "wonder" and item.item_id == wonder_id:
                city.queue.pop(i)
                faction.gold += item.progress * consolation
                state.add_log(f"{city.name} abandons the "
                              f"{wonder_id.replace('_', ' ')}.")
                break
