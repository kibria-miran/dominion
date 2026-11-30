"""Map generation invariants and determinism."""

from __future__ import annotations

import pytest

from dominion import config
from dominion.core.map_gen import generate_map, validate_start
from dominion.core.rng import GameRNG


@pytest.mark.parametrize("map_type", ["pangaea", "continents", "islands"])
@pytest.mark.parametrize("size", ["tiny", "small"])
def test_generated_maps_are_well_formed(map_type, size):
    width, height = config.MAP_SIZES[size]
    generated = generate_map(width, height, map_type, GameRNG(99), 3)
    grid = generated.terrain
    assert grid.width == width and grid.height == height
    assert len(grid.tiles) == height
    assert all(len(row) == width for row in grid.tiles)
    land = 0
    for y in range(height):
        for x in range(width):
            tile = grid.get(x, y)
            assert tile.x == x and tile.y == y
            assert tile.terrain in config.TERRAINS
            if tile.is_land and tile.passable:
                land += 1
    assert land >= (width * height) // 8, "map should contain a usable amount of land"
    assert all(tile.terrain != "mountains" for tile in [grid.get(x, y)
                                                        for x, y in generated.starts])


def test_starts_are_valid_and_separated():
    generated = generate_map(60, 30, "continents", GameRNG(7), 4)
    starts = generated.starts
    assert len(starts) == 4
    assert len(set(starts)) == 4
    for pos in starts:
        assert validate_start(generated.terrain, pos)
    for i, a in enumerate(starts):
        for b in starts[i + 1:]:
            dist = max(abs(a[0] - b[0]), abs(a[1] - b[1]))
            assert dist >= 6, f"starts too close: {a} and {b}"


def test_same_seed_same_map():
    a = generate_map(40, 24, "pangaea", GameRNG(123), 3)
    b = generate_map(40, 24, "pangaea", GameRNG(123), 3)
    assert a.starts == b.starts
    assert a.ruins == b.ruins
    assert a.terrain == b.terrain


def test_different_seeds_differ():
    a = generate_map(40, 24, "pangaea", GameRNG(1), 3)
    b = generate_map(40, 24, "pangaea", GameRNG(2), 3)
    assert a.terrain != b.terrain or a.starts != b.starts


def test_tiles_are_immutable():
    generated = generate_map(30, 20, "islands", GameRNG(5), 2)
    tile = generated.terrain.get(0, 0)
    with pytest.raises(Exception):
        tile.terrain = "plains"  # type: ignore[misc]
