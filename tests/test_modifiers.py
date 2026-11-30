"""Content modifiers that affect growth, movement, city defense, and XP."""

from __future__ import annotations

from dominion.core import combat, economy
from dominion.core.commands import BeginFactionTurn, execute_command
from dominion.core.game import create_game


def _state():
    return create_game(seed=717, map_size="tiny", num_ais=1,
                       human_faction="aurelia", max_turns=30)


def test_production_bonus_alias_and_growth_bonus():
    state = _state()
    faction = state.factions["aurelia"]
    faction.techs.append("mining")  # uses production_bonus in content
    assert economy.tech_mod_total(state, faction, "prod_bonus") > 0
    faction.techs.append("pottery")
    assert economy.tech_mod_total(state, faction, "growth_bonus") > 0


def test_movement_bonus_applies_on_turn_start():
    state = _state()
    faction = state.factions["aurelia"]
    unit = next(u for u in state.faction_units("aurelia") if u.unit_type == "warrior")
    base = float(state.content.units["warrior"]["move"])
    faction.techs.append("the_wheel")
    execute_command(state, BeginFactionTurn(faction_id="aurelia"))
    assert unit.max_mp == base + 1
    assert unit.mp == unit.max_mp


def test_city_tech_defense_increases_strength():
    state = _state()
    city = next(iter(state.faction_cities("aurelia")))
    before = combat.compute_city_strength(state, city).total
    state.factions["aurelia"].techs.append("masonry")
    after = combat.compute_city_strength(state, city).total
    assert after > before


def test_unit_xp_building_effect_is_summed():
    state = _state()
    city = next(iter(state.faction_cities("aurelia")))
    city.buildings.append("barracks")
    assert economy.building_effect(state, city, "unit_xp") > 0
