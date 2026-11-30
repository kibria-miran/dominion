"""Determinism, golden hashes, and RNG isolation."""

from __future__ import annotations

import random

from dominion.core.game import Game, create_game
from dominion.core.hashing import hash_state
from dominion.core.rng import GameRNG

# Golden digests for tiny / seed 1234 / 2 AI / human aurelia.  These pin the
# complete simulation so accidental rule, ordering, or RNG changes are caught.
GOLDEN_INITIAL = "385b9e365e5ac9d3d1fac0a09b73787511647a06836af2ee99019d64f0bed5ca"
GOLDEN_AFTER_5_ROUNDS = "c86984ee77893d5043cabb03ff1ad6a3933793261fd4bf05399c548aa582b074"


def _new_state():
    return create_game(seed=1234, map_size="tiny", num_ais=2,
                       human_faction="aurelia", max_turns=50)


def test_initial_state_matches_golden():
    assert hash_state(_new_state()) == GOLDEN_INITIAL


def test_five_rounds_match_golden():
    state = _new_state()
    game = Game(state, autosave=False)
    for _ in range(5):
        game.run_round()
    assert hash_state(state) == GOLDEN_AFTER_5_ROUNDS


def test_repeated_runs_are_identical():
    hashes = []
    for _ in range(2):
        state = _new_state()
        game = Game(state, autosave=False)
        for _ in range(8):
            game.run_round()
        hashes.append(hash_state(state))
    assert hashes[0] == hashes[1]


def test_rng_is_seeded_and_serialisable():
    a = GameRNG(11)
    b = GameRNG(11)
    assert [a.random() for _ in range(5)] == [b.random() for _ in range(5)]
    saved = a.get_state()
    first = a.random()
    restored = GameRNG.from_state(saved)
    assert restored.random() == first


def test_game_rng_does_not_touch_global_random():
    random.seed(999)
    expected = random.random()
    random.seed(999)
    rng = GameRNG(1)
    for _ in range(100):
        rng.random()
    assert random.random() == expected


def test_hash_ignores_logs_by_default():
    state = _new_state()
    before = hash_state(state)
    state.add_log("a purely cosmetic log line")
    assert hash_state(state) == before
