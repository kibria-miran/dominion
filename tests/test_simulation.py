"""Headless simulation invariants and a coarse performance guard."""

from __future__ import annotations

import time

from dominion.core.game import Game, create_game


def assert_invariants(state):
    w, h = state.terrain.width, state.terrain.height
    for uid, unit in state.units.items():
        assert unit.id == uid
        assert 0 <= unit.x < w and 0 <= unit.y < h
        assert 0 <= unit.hp <= unit.max_hp
        assert 0 <= unit.mp <= unit.max_mp + 1e-6
        assert unit.faction_id in state.factions
    for cid, city in state.cities.items():
        assert city.id == cid
        assert 0 <= city.x < w and 0 <= city.y < h
        assert city.pop >= 1
        assert 0 <= city.hp <= city.max_hp
        assert city.faction_id in state.factions
        assert (city.x, city.y) in city.territory
    for fid, vision in state.visions.items():
        assert vision.visible <= vision.explored
    assert state.next_unit_id > max(state.units, default=0)
    assert state.next_city_id > max(state.cities, default=0)
    assert len(state.command_log) <= 20_000


def test_twenty_five_round_tiny_simulation_stays_consistent():
    state = create_game(seed=909, map_size="tiny", num_ais=2,
                        human_faction=None, max_turns=60)
    game = Game(state, autosave=False)
    for _ in range(25):
        if state.game_over:
            break
        game.run_round()
        assert_invariants(state)
    assert state.turn >= 25
    assert state.cities, "AI factions should have cities"


def test_small_map_simulation_is_reasonably_fast():
    state = create_game(seed=17, map_size="small", num_ais=3,
                        human_faction=None, max_turns=120)
    game = Game(state, autosave=False)
    started = time.monotonic()
    for _ in range(40):
        if state.game_over:
            break
        game.run_round()
    elapsed = time.monotonic() - started
    assert elapsed < 30.0, f"40 rounds took {elapsed:.1f}s"
    assert_invariants(state)


def test_game_eventually_declares_a_winner_at_turn_limit():
    state = create_game(seed=21, map_size="tiny", num_ais=2,
                        human_faction=None, max_turns=40)
    game = Game(state, autosave=False)
    for _ in range(45):
        if state.game_over:
            break
        game.run_round()
    assert state.game_over
    assert state.winner in state.factions
    assert state.victory_type in ("domination", "science", "culture", "score")
