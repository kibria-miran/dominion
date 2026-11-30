"""AI belief filtering and planner safety."""

from __future__ import annotations

from dominion.ai.beliefs import BeliefMap
from dominion.ai.planner import AIController
from dominion.core.game import create_game
from dominion.core.vision import audited_belief_state


def _state():
    return create_game(seed=808, map_size="small", num_ais=2,
                       human_faction="aurelia", max_turns=50)


def test_beliefs_include_all_own_assets():
    state = _state()
    beliefs = BeliefMap.from_state(state, "aurelia")
    assert set(beliefs.own_units) == {u.id for u in state.faction_units("aurelia")}
    assert set(beliefs.own_cities) == {c.id for c in state.faction_cities("aurelia")}


def test_hidden_enemy_units_are_not_believed():
    state = _state()
    beliefs = BeliefMap.from_state(state, "aurelia")
    visible = state.visions["aurelia"].visible
    for uid in beliefs.enemy_units:
        unit = state.units[uid]
        assert (unit.x, unit.y) in visible, "AI believed in an invisible unit"


def test_hidden_enemy_cities_are_not_believed():
    state = _state()
    beliefs = BeliefMap.from_state(state, "aurelia")
    visible = state.visions["aurelia"].visible
    explored = state.visions["aurelia"].explored
    for sighting in beliefs.enemy_cities.values():
        assert (sighting.x, sighting.y) in explored
        if sighting.turn == state.turn:
            assert (sighting.x, sighting.y) in visible


def test_audited_belief_state_matches_belief_sightings():
    state = _state()
    audit = audited_belief_state(state, "aurelia")
    beliefs = BeliefMap.from_state(state, "aurelia")
    assert audit["explored"] == beliefs.explored
    assert audit["visible"] == beliefs.visible
    assert {u[0] for u in audit["units"]} == set(beliefs.enemy_units)
    assert {c[0] for c in audit["cities"]} == set(beliefs.enemy_cities)


def test_planner_only_issues_commands_for_its_own_faction():
    state = _state()
    ai_faction = next(fid for fid, f in state.factions.items()
                      if not f.is_human and not f.is_barbarian)
    state.command_log.clear()
    controller = AIController(state)
    controller.take_turn(ai_faction)
    assert ai_faction in state.ai_debug
    assert "goals" in state.ai_debug[ai_faction]
    for entry in state.command_log:
        assert entry["faction"] == ai_faction


def test_planner_makes_progress_without_exceptions():
    state = _state()
    ai_faction = next(fid for fid, f in state.factions.items()
                      if not f.is_human and not f.is_barbarian)
    controller = AIController(state)
    for _ in range(3):
        state.visions[ai_faction]  # ensure vision exists
        controller.take_turn(ai_faction)
    assert state.factions[ai_faction].alive
