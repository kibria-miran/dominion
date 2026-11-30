"""Combat math and command-level combat resolution."""

from __future__ import annotations

import math

import pytest

from dominion import config
from dominion.core import combat
from dominion.core.commands import Attack, CommandError, execute_command
from dominion.core.entities import Unit
from dominion.core.game import create_game


def test_win_probability_bounds_and_monotonicity():
    assert combat.compute_win_probability(1, 1000) == pytest.approx(config.COMBAT_WIN_PROB_MIN)
    assert combat.compute_win_probability(1000, 1) == pytest.approx(config.COMBAT_WIN_PROB_MAX)
    ps = [combat.compute_win_probability(a, 10) for a in (5, 10, 20, 40)]
    assert ps == sorted(ps)
    assert all(0 < p < 1 for p in ps)


def test_strength_breakdown_positive():
    state = create_game(seed=11, map_size="tiny", num_ais=1,
                        human_faction="aurelia", max_turns=20)
    unit = next(u for u in state.faction_units("aurelia")
                if u.unit_type not in ("settler", "worker"))
    sb = combat.compute_unit_strength(state, unit, is_attack=True, defender_pos=(unit.x, unit.y))
    assert sb.total > 0
    assert not math.isnan(sb.total)


def _adjacent_enemy(state, unit):
    for x, y in state.terrain.neighbors(unit.x, unit.y, False):
        tile = state.terrain.get(x, y)
        if tile.is_land and tile.passable and not state.city_at(x, y):
            enemy = Unit(
                id=state.next_unit_id, unit_type="barbarian_raider",
                faction_id="barbarians", x=x, y=y, hp=80, max_hp=100,
                mp=2.0, max_mp=2.0,
            )
            state.next_unit_id += 1
            state.units[enemy.id] = enemy
            return enemy
    pytest.skip("no adjacent land tile available on this generated map")


def test_attack_command_resolves_and_sets_mp():
    state = create_game(seed=12, map_size="tiny", num_ais=1,
                        human_faction="aurelia", max_turns=20)
    attacker = next(u for u in state.faction_units("aurelia")
                    if u.unit_type == "warrior")
    enemy = _adjacent_enemy(state, attacker)
    attacker.mp = attacker.max_mp
    result = execute_command(state, Attack(faction_id="aurelia",
                                           attacker_id=attacker.id,
                                           target_x=enemy.x, target_y=enemy.y))
    assert "error" not in result
    assert attacker.mp == 0
    assert attacker.id not in state.units or attacker.hp >= 0
    assert enemy.id not in state.units or 0 <= enemy.hp <= enemy.max_hp


def test_attack_requires_a_target():
    state = create_game(seed=13, map_size="tiny", num_ais=1,
                        human_faction="aurelia", max_turns=20)
    attacker = next(u for u in state.faction_units("aurelia")
                    if u.unit_type == "warrior")
    empty = None
    for x, y in state.terrain.neighbors(attacker.x, attacker.y, False):
        if not state.units_at(x, y) and not state.city_at(x, y):
            empty = (x, y)
            break
    if empty is None:
        pytest.skip("no empty adjacent tile")
    with pytest.raises(CommandError):
        execute_command(state, Attack(faction_id="aurelia",
                                      attacker_id=attacker.id,
                                      target_x=empty[0], target_y=empty[1]))


def test_civilian_cannot_attack():
    state = create_game(seed=14, map_size="tiny", num_ais=1,
                        human_faction="aurelia", max_turns=20)
    worker = next(u for u in state.faction_units("aurelia")
                  if u.unit_type == "worker")
    ok, reason = combat.unit_can_attack(state, worker)
    assert not ok and "Civilian" in reason


def test_xp_levels_and_unlocks_promotions():
    unit = Unit(id=1, unit_type="warrior", faction_id="aurelia", x=0, y=0,
                hp=100, max_hp=100, mp=2, max_mp=2)
    assert combat.grant_xp(unit, config.XP_PER_LEVEL[0])
    assert unit.level == 1
    combat.refresh_promotion_choices(unit)
    assert unit.promotion_choices
