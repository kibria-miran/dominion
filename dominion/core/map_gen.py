"""Procedural map generation: value noise, terrain, rivers, resources, starts."""

from __future__ import annotations

from dataclasses import dataclass

from dominion import config
from dominion.core.rng import GameRNG
from dominion.core.terrain import TerrainGrid, Tile

LATITUDE_TUNDRA_ROWS = 2


@dataclass
class GeneratedMap:
    terrain: TerrainGrid
    starts: list[tuple[int, int]]
    ruins: list[tuple[int, int]]


def _lattice(rng: GameRNG, width: int, height: int, cells: int) -> dict[tuple[int, int], float]:
    gw = cells + 1
    gh = max(2, int(cells * height / max(1, width)) + 1)
    return {(x, y): rng.random() for x in range(gw) for y in range(gh)}


def _smooth(lattice: dict[tuple[int, int], float], width: int, height: int,
            cells: int) -> dict[tuple[int, int], float]:
    gw = cells + 1
    gh = max(2, int(cells * height / max(1, width)) + 1)
    out: dict[tuple[int, int], float] = {}
    for y in range(height):
        fy = y / max(1, height - 1) * gh
        y0 = min(int(fy), gh - 1)
        ty = fy - y0
        for x in range(width):
            fx = x / max(1, width - 1) * gw
            x0 = min(int(fx), gw - 1)
            tx = fx - x0
            v00 = lattice[(x0, y0)]
            v10 = lattice[(min(x0 + 1, gw - 1), y0)]
            v01 = lattice[(x0, min(y0 + 1, gh - 1))]
            v11 = lattice[(min(x0 + 1, gw - 1), min(y0 + 1, gh - 1))]
            top = v00 * (1 - tx) + v10 * tx
            bottom = v01 * (1 - tx) + v11 * tx
            out[(x, y)] = top * (1 - ty) + bottom * ty
    return out


def _shape(x: int, y: int, width: int, height: int, map_type: str) -> float:
    nx = (x + 0.5) / width * 2 - 1
    ny = (y + 0.5) / height * 2 - 1
    d = max(abs(nx), abs(ny))
    edge = 1.0 - d * d
    if map_type == "pangaea":
        return edge ** 0.8
    if map_type == "continents":
        return edge ** 0.45
    return edge ** 0.15


def _classify(elevation: float, moisture: float, y: int, height: int) -> str:
    if y < LATITUDE_TUNDRA_ROWS or y >= height - LATITUDE_TUNDRA_ROWS:
        return "mountains" if elevation > 0.80 else "tundra"
    if elevation > 0.86:
        return "mountains"
    if elevation > 0.74:
        return "hills"
    if elevation > 0.44:
        if moisture > 0.72:
            return "swamp"
        if moisture > 0.55:
            return "forest"
        return "plains" if moisture < 0.42 else "grassland"
    if moisture < 0.30 and 0.30 < y < height * 0.7:
        return "desert"
    if elevation > 0.40:
        return "grassland" if moisture > 0.45 else "plains"
    return "shallow"


def _terrain_grid(rng: GameRNG, width: int, height: int, map_type: str) -> TerrainGrid:
    coarse_l = _lattice(rng, width, height, 6)
    fine_l = _lattice(rng, width, height, 13)
    coarse = _smooth(coarse_l, width, height, 6)
    fine = _smooth(fine_l, width, height, 13)
    rows = []
    for y in range(height):
        row = []
        for x in range(width):
            elevation = (coarse[(x, y)] * 0.72 + fine[(x, y)] * 0.28) \
                * _shape(x, y, width, height, map_type)
            terrain = _classify(elevation, fine[(x, y)], y, height)
            if terrain in config.WATER_TERRAINS and elevation < 0.30:
                terrain = "deep_ocean"
            row.append((x, y, terrain))
        rows.append(row)
    grid_rows = tuple(tuple(Tile(*entry) for entry in row) for row in rows)
    return TerrainGrid(width=width, height=height, tiles=grid_rows)


def land_region_sizes(grid: TerrainGrid) -> dict[tuple[int, int], int]:
    """Map each passable land tile to the size of its connected land region."""
    sizes: dict[tuple[int, int], int] = {}
    for sx, sy in grid.all_positions():
        tile = grid.get(sx, sy)
        if not tile.is_land or not tile.passable or (sx, sy) in sizes:
            continue
        stack, seen = [(sx, sy)], {(sx, sy)}
        while stack:
            x, y = stack.pop()
            for nx, ny in grid.neighbors(x, y, False):
                if (nx, ny) not in seen:
                    nt = grid.get(nx, ny)
                    if nt.is_land and nt.passable:
                        seen.add((nx, ny))
                        stack.append((nx, ny))
        for pos in seen:
            sizes[pos] = len(seen)
    return sizes


def has_food_within_3(grid: TerrainGrid, pos: tuple[int, int]) -> bool:
    px, py = pos
    for dy in range(-3, 4):
        for dx in range(-3, 4):
            nx, ny = px + dx, py + dy
            if not grid.in_bounds(nx, ny):
                continue
            tile = grid.get(nx, ny)
            if tile.resource in ("fish", "fertile"):
                return True
            if tile.is_land and tile.yields()[0] > 0:
                return True
    return False


def validate_start(terrain: TerrainGrid, pos: tuple[int, int]) -> bool:
    try:
        tile = terrain.get(*pos)
    except IndexError:
        return False
    if not tile.is_land or not tile.passable or tile.terrain == "mountains":
        return False
    if not has_food_within_3(terrain, pos):
        return False
    return land_region_sizes(terrain).get(pos, 0) >= 4


def _carve_rivers(grid: TerrainGrid, rng: GameRNG, target: int) -> set[tuple[int, int]]:
    rivers: set[tuple[int, int]] = set()
    highlands = [(x, y) for x, y in grid.all_positions()
                 if grid.get(x, y).terrain in ("hills", "mountains")]
    if not highlands:
        return rivers
    for _ in range(target):
        x, y = rng.choice(highlands)
        for _step in range(grid.width + grid.height):
            tile = grid.get(x, y)
            if tile.is_water:
                break
            rivers.add((x, y))
            downhill = [p for p in grid.neighbors(x, y, False)
                        if grid.get(*p).is_land]
            if not downhill:
                break
            x, y = rng.choice(downhill)
    return rivers


def _rebuild(grid: TerrainGrid, mutate) -> None:
    rows = []
    for y in range(grid.height):
        row = []
        for x in range(grid.width):
            row.append(mutate(grid.get(x, y)))
        rows.append(tuple(row))
    object.__setattr__(grid, "tiles", tuple(rows))


def _place_rivers(grid: TerrainGrid, rivers: set[tuple[int, int]]) -> None:
    _rebuild(grid, lambda t: Tile(x=t.x, y=t.y, terrain=t.terrain,
                                  river=(t.x, t.y) in rivers, resource=t.resource))


def _place_resources(grid: TerrainGrid, rng: GameRNG) -> None:
    def mutate(tile: Tile) -> Tile:
        resource = tile.resource
        if tile.is_water and tile.terrain == config.COAST_TERRAIN \
                and rng.random() < 0.06:
            resource = "fish"
        elif tile.is_land and tile.passable and resource is None \
                and rng.random() < 0.05:
            resource = rng.choice(("iron", "horses", "gems", "fertile", "oil"))
        return Tile(x=tile.x, y=tile.y, terrain=tile.terrain, river=tile.river,
                    resource=resource)
    _rebuild(grid, mutate)


def _pick_starts(grid: TerrainGrid, rng: GameRNG,
                 num_starts: int) -> list[tuple[int, int]]:
    candidates = [(x, y) for x, y in grid.all_positions()
                  if grid.get(x, y).is_land and grid.get(x, y).passable]
    rng.shuffle(candidates)
    starts: list[tuple[int, int]] = []
    min_dist = max(config.MIN_START_DISTANCE, 2)
    while len(starts) < num_starts and min_dist >= 2:
        for pos in candidates:
            if validate_start(grid, pos) and all(
                    max(abs(pos[0] - s[0]), abs(pos[1] - s[1])) >= min_dist
                    for s in starts):
                starts.append(pos)
                if len(starts) == num_starts:
                    break
        if len(starts) < num_starts:
            min_dist -= 1
    return starts


def _place_ruins(grid: TerrainGrid, rng: GameRNG,
                 starts: list[tuple[int, int]]) -> list[tuple[int, int]]:
    candidates = [(x, y) for x, y in grid.all_positions()
                  if grid.get(x, y).is_land and grid.get(x, y).passable
                  and grid.get(x, y).terrain != "mountains"
                  and all(max(abs(x - sx), abs(y - sy)) >= 3 for sx, sy in starts)]
    rng.shuffle(candidates)
    count = max(3, (grid.width * grid.height) // 90)
    return candidates[:count]


def generate_map(width: int, height: int, map_type: str, rng: GameRNG,
                 num_starts: int) -> GeneratedMap:
    if map_type not in config.MAP_TYPES:
        raise ValueError(f"unknown map type '{map_type}'")
    grid = _terrain_grid(rng, width, height, map_type)
    _place_rivers(grid, _carve_rivers(grid, rng, max(2, (width * height) // 120)))
    _place_resources(grid, rng)
    starts = _pick_starts(grid, rng, num_starts)
    ruins = _place_ruins(grid, rng, starts)
    return GeneratedMap(terrain=grid, starts=starts, ruins=ruins)
