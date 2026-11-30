"""Command validation, vision updates, research, and turn lifecycle."""

from __future__ import annotations

import pytest

from dominion.core.commands import (
    CommandError,
    DeclareWar,
    EndFactionTurn,
    MoveUnit,
    SetResearch,
    execute_command,
)
from dominion.core.game import Game, create_game
from dominion.core.hashing import hash_state
from dominion.core import research


def _state():
    return create_game(seed=555, map_size="tiny", num_ais=2,
                       human_faction="aurelia", max_turns=40)


def test_invalid_command_does_not_mutate_state():
    state = _state()
    before = hash_state(state)
    with pytest.raises(CommandError):
        execute_command(state, SetResearch(faction_id="aurelia", tech_id="not_a_tech"))
    assert hash_state(state) == before


def test_move_consumes_movement_and_logs_command():
    state = _state()
    unit = next(u for u in state.faction_units("aurelia") if u.unit_type == "warrior")
    from dominion.core import pathfinding
    options = pathfinding.reachable_tiles(state, unit)
    if not options:
        pytest.skip("no reachable movement target")
    destination = min(options, key=lambda p: (options[p], p))
    mp_before = unit.mp
    execute_command(state, MoveUnit(faction_id="aurelia", unit_id=unit.id,
                                    x=destination[0], y=destination[1]))
    assert (unit.x, unit.y) == destination
    assert unit.mp < mp_before
    assert state.command_log[-1]["type"] == "MoveUnit"


def test_research_must_be_available():
    state = _state()
    faction = state.factions["aurelia"]
    available = research.available_techs(state, faction)
    assert available
    execute_command(state, SetResearch(faction_id="aurelia", tech_id=available[0]))
    assert faction.current_tech == available[0]


def test_war_required_before_attacking_another_civilization():
    state = _state()
    attacker = next(u for u in state.faction_units("aurelia")
                    if u.unit_type == "warrior")
    # Put a foreign (non-barbarian) unit right next to our warrior.
    other = next(fid for fid in ("khorvash", "thalassia") if fid in state.factions)
    from dominion.core.entities import Unit
    spot = None
    for x, y in state.terrain.neighbors(attacker.x, attacker.y, False):
        tile = state.terrain.get(x, y)
        if tile.is_land and tile.passable and not state.units_at(x, y):
            spot = (x, y)
            break
    if spot is None:
        pytest.skip("no adjacent tile")
    target = Unit(id=state.next_unit_id, unit_type="warrior", faction_id=other,
                  x=spot[0], y=spot[1], hp=100, max_hp=100, mp=2, max_mp=2)
    state.next_unit_id += 1
    state.units[target.id] = target
    state.get_relation("aurelia", other).met = True
    state.get_relation("aurelia", other).state = "peace"
    from dominion.core.commands import Attack
    with pytest.raises(CommandError, match="declare war"):
        execute_command(state, Attack(faction_id="aurelia", attacker_id=attacker.id,
                                      target_x=target.x, target_y=target.y))
    execute_command(state, DeclareWar(faction_id="aurelia", target=other))
    assert state.is_at_war("aurelia", other)
    result = execute_command(state, Attack(faction_id="aurelia", attacker_id=attacker.id,
                                           target_x=target.x, target_y=target.y))
    assert "error" not in result


def test_vision_is_fogged_at_start():
    state = _state()
    vision = state.visions["aurelia"]
    explored = len(vision.explored)
    total = state.terrain.width * state.terrain.height
    assert 0 < explored < total
    for city in state.faction_cities("aurelia"):
        assert (city.x, city.y) in vision.visible
    # The far side of the map is hidden.
    unseen = [(x, y) for y in range(state.terrain.height)
              for x in range(state.terrain.width) if (x, y) not in vision.explored]
    assert unseen


def test_vision_recomputes_after_movement():
    state = _state()
    unit = next(u for u in state.faction_units("aurelia") if u.unit_type == "warrior")
    before = set(state.visions["aurelia"].explored)
    # Move as far as the unit's movement allows.
    from dominion.core import pathfinding
    options = pathfinding.reachable_tiles(state, unit)
    if not options:
        pytest.skip("no reachable tiles")
    dest = max(options, key=lambda p: (abs(p[0] - unit.x) + abs(p[1] - unit.y)))
    execute_command(state, MoveUnit(faction_id="aurelia", unit_id=unit.id,
                                    x=dest[0], y=dest[1]))
    after = state.visions["aurelia"].explored
    assert after >= before
    assert state.vision_dirty is False


def test_turn_lifecycle_advances_and_returns_control():
    state = _state()
    game = Game(state, autosave=False)
    start_turn = state.turn
    game.end_turn()
    assert state.turn == start_turn + 1
    assert state.active_faction_id == "aurelia"
    assert state.factions["aurelia"].alive


def test_commands_are_rejected_after_game_over():
    state = _state()
    state.game_over = True
    from dominion.core.commands import SetResearch
    game = Game(state, autosave=False)
    with pytest.raises(CommandError):
        game.execute(SetResearch(faction_id="aurelia", tech_id="pottery"))
