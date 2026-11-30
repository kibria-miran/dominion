"""Faction begin/end turn processing: economy tick, movement, healing, growth."""

from __future__ import annotations

from dominion import config
from dominion.core import economy, research


def begin_faction_turn(state, faction_id: str) -> None:
    faction = state.factions.get(faction_id)
    if faction is None or not faction.alive:
        return
    _economy_tick(state, faction)
    _reset_units(state, faction)
    _advance_workers(state, faction)
    _heal_units(state, faction)
    _clear_turn_flags(state, faction)


def end_faction_turn(state, faction_id: str) -> None:
    faction = state.factions.get(faction_id)
    if faction is None or not faction.alive:
        return
    state.active_faction_id = faction_id


def _economy_tick(state, faction) -> None:
    income = economy.faction_income(state, faction)
    faction.gold += income["gold"]
    culture = income["culture"]
    faction.culture_per_turn = culture
    faction.culture_total += culture

    research.advance_research(state, faction, income["science"])

    from dominion.core.research import available_techs
    if faction.current_tech is None:
        available = available_techs(state, faction)
        faction.current_tech = available[0] if available else None

    for city in state.faction_cities(faction.id):
        yields = economy.city_yields(state, city)
        consumption = city.pop * 2.0
        city.food_bucket += yields["food"] - consumption
        threshold = economy.growth_threshold(city)
        if city.food_bucket >= threshold:
            city.pop += 1
            city.food_bucket -= threshold
            state.add_log(f"{city.name} grows to {city.pop}.")
        elif city.food_bucket < 0:
            if city.pop > 1:
                city.pop -= config.STARVATION_PENALTY_POP
                state.add_log(f"{city.name} is starving.")
            city.food_bucket = 0.0
        city.happiness = economy.city_happiness(state, city)
        if city.happiness <= config.REBEL_THRESHOLD:
            _spawn_rebels(state, city)

        if city.queue:
            item = city.queue[0]
            item.progress += yields["prod"] + city.production_overflow
            city.production_overflow = 0.0
            if item.progress >= item.cost:
                overflow = item.progress - item.cost
                completed = economy.complete_production(state, city)
                if completed and city.queue:
                    city.queue[0].progress += overflow
                elif completed:
                    city.production_overflow = overflow

    while faction.gold < 0 and state.faction_units(faction.id):
        economy.disband_weakest_unit(state, faction)
        income = economy.faction_income(state, faction)
        faction.gold += max(0.0, income["gold"])


def _spawn_rebels(state, city) -> None:
    city.happiness = 0.0
    if city.pop > 1:
        city.pop -= 1
    state.spawn_unit("barbarian_raider", config.BARBARIAN_FACTION_ID,
                     city.x, city.y)
    state.add_log(f"Unrest boils over in {city.name}!")


def _reset_units(state, faction) -> None:
    for unit in state.faction_units(faction.id):
        spec = state.content.units[unit.unit_type]
        base = float(spec["move"])
        bonus = 0.0
        for tech_id in faction.techs:
            mods = state.content.techs.get(tech_id, {}).get("modifiers", {})
            bonus += float(mods.get("movement_bonus", 0.0))
        for promo_id in unit.promotions:
            for promo in config.PROMOTIONS:
                if promo["id"] == promo_id:
                    bonus += float(promo["modifiers"].get("movement_bonus", 0.0))
        unit.max_mp = base + bonus
        unit.mp = unit.max_mp
        unit.ranged_attacked_this_turn = False


def _advance_workers(state, faction) -> None:
    done = []
    for unit in state.faction_units(faction.id):
        if not unit.worker_task or unit.worker_turns_left <= 0:
            continue
        unit.worker_turns_left -= 1
        if unit.worker_turns_left <= 0:
            state.improvements[(unit.x, unit.y)] = unit.worker_task
            state.add_log(f"{config.IMPROVEMENTS[unit.worker_task]['name']} "
                          f"completed near {unit.x},{unit.y}.")
            unit.worker_task = None
            done.append(unit.id)
    _ = done


def _heal_units(state, faction) -> None:
    for unit in state.faction_units(faction.id):
        if unit.hp <= 0 or unit.hp >= unit.max_hp:
            continue
        in_city = state.city_at(unit.x, unit.y) is not None
        if in_city or unit.fortified_turns > 0 or unit.mp == unit.max_mp:
            heal = 10 + int(economy.tech_mod_total(state, faction, "healing"))
            for promo_id in unit.promotions:
                for promo in config.PROMOTIONS:
                    if promo["id"] == promo_id:
                        heal += int(promo["modifiers"].get("healing", 0))
            unit.hp = min(unit.max_hp, unit.hp + heal)


def _clear_turn_flags(state, faction) -> None:
    for city in state.faction_cities(faction.id):
        city.rush_buys_this_turn = 0
        city.attacked_this_turn = False
    for rel in state.relations.values():
        if rel.state == "war" and faction.id in (rel.a, rel.b):
            rel.war_turns += 1
            faction.war_weariness[rel.a if faction.id == rel.b else rel.b] = \
                faction.war_weariness.get(rel.a if faction.id == rel.b else rel.b,
                                          0.0) + config.WAR_WEARINESS_PER_WAR_TURN
        if rel.peace_cooldown > 0:
            rel.peace_cooldown -= 1
