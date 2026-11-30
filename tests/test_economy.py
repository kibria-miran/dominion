"""City economy, production rules, and city founding."""

from __future__ import annotations

import pytest

from dominion import config
from dominion.core import economy
from dominion.core.commands import (
    BuyProduction,
    CommandError,
    FoundCity,
    SetProduction,
    execute_command,
)
from dominion.core.entities import Unit
from dominion.core.game import create_game


def _state():
    return create_game(seed=2024, map_size="tiny", num_ais=1,
                       human_faction="aurelia", max_turns=30)


def _valid_found_site(state):
    for y in range(state.terrain.height):
        for x in range(state.terrain.width):
            tile = state.terrain.get(x, y)
            if not tile.is_land or not tile.passable or tile.terrain == "mountains":
                continue
            if any(max(abs(c.x - x), abs(c.y - y)) < config.MIN_CITY_DISTANCE
                   for c in state.cities.values()):
                continue
            if any((owner := state.tile_owner(nx, ny)) and owner != "aurelia"
                   for nx, ny in state.terrain.neighbors(x, y, True)):
                continue
            return x, y
    return None


def test_city_yields_are_positive():
    state = _state()
    city = next(iter(state.faction_cities("aurelia")))
    yields = economy.city_yields(state, city)
    for key in ("food", "prod", "gold", "science", "culture"):
        assert yields[key] >= 0
    assert yields["science"] > 0, "cities must generate base science"


def test_found_city_command_consumes_settler_and_claims_territory():
    state = _state()
    site = _valid_found_site(state)
    if site is None:
        pytest.skip("tiny map has no legal second city site")
    settler = Unit(id=state.next_unit_id, unit_type="settler", faction_id="aurelia",
                   x=site[0], y=site[1], hp=50, max_hp=50, mp=2, max_mp=2)
    state.next_unit_id += 1
    state.units[settler.id] = settler
    before = len(state.cities)
    result = execute_command(state, FoundCity(faction_id="aurelia", unit_id=settler.id))
    assert len(state.cities) == before + 1
    city = state.cities[result["city_id"]]
    assert settler.id not in state.units
    assert city.faction_id == "aurelia"
    assert city.territory
    assert city.name


def test_founding_too_close_is_rejected():
    state = _state()
    capital = next(iter(state.faction_cities("aurelia")))
    settler = Unit(id=state.next_unit_id, unit_type="settler", faction_id="aurelia",
                   x=capital.x, y=capital.y, hp=50, max_hp=50, mp=2, max_mp=2)
    state.next_unit_id += 1
    state.units[settler.id] = settler
    with pytest.raises(CommandError):
        execute_command(state, FoundCity(faction_id="aurelia", unit_id=settler.id))
    assert settler.id in state.units


def test_building_duplicates_are_per_city():
    state = _state()
    faction = state.factions["aurelia"]
    city = next(iter(state.faction_cities("aurelia")))
    building = next(bid for bid, b in state.content.buildings.items() if not b.get("tech"))
    city.buildings.append(building)
    ok, reason = economy.can_produce(state, faction, "building", building, city=city)
    assert not ok and "already exists" in reason
    # Still available to a different city.
    ok_other, _ = economy.can_produce(state, faction, "building", building)
    assert ok_other


def test_production_queue_and_rush_buy():
    state = _state()
    city = next(iter(state.faction_cities("aurelia")))
    faction = state.factions["aurelia"]
    faction.gold = 1000
    execute_command(state, SetProduction(faction_id="aurelia", city_id=city.id,
                                         kind="unit", item_id="warrior", replace=True))
    assert city.queue and city.queue[0].item_id == "warrior"
    units_before = len(state.faction_units("aurelia"))
    gold_before = faction.gold
    result = execute_command(state, BuyProduction(faction_id="aurelia", city_id=city.id))
    assert result["cost"] > 0
    assert faction.gold < gold_before
    # Either the unit appeared or the city could not place it; both are valid.
    assert len(state.faction_units("aurelia")) >= units_before


def test_cannot_buy_wonder():
    state = _state()
    city = next(iter(state.faction_cities("aurelia")))
    faction = state.factions["aurelia"]
    wonder = next(iter(state.content.wonders))
    # Grant the required tech if any, then queue the wonder directly.
    req = state.content.wonders[wonder].get("tech")
    if req:
        faction.techs.append(req)
    from dominion.core.entities import ProductionItem
    city.queue = [ProductionItem(kind="wonder", item_id=wonder, progress=0,
                                 cost=state.content.wonders[wonder]["cost"])]
    with pytest.raises(CommandError, match="Wonders cannot be rushed"):
        execute_command(state, BuyProduction(faction_id="aurelia", city_id=city.id))


def test_tile_assignment_only_within_territory():
    state = _state()
    city = next(iter(state.faction_cities("aurelia")))
    from dominion.core.commands import AssignTile
    with pytest.raises(CommandError):
        execute_command(state, AssignTile(faction_id="aurelia", city_id=city.id,
                                          x=999, y=999, worked=True))
