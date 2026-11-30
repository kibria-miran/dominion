"""Shared immutable terrain grid.  Fog/vision is stored per faction elsewhere."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator

from dominion import config


@dataclass(frozen=True)
class Tile:
    x: int
    y: int
    terrain: str
    river: bool = False
    resource: str | None = None

    @property
    def spec(self) -> dict:
        return config.TERRAINS[self.terrain]

    @property
    def is_land(self) -> bool:
        return bool(self.spec["land"])

    @property
    def is_water(self) -> bool:
        return not self.is_land

    @property
    def passable(self) -> bool:
        return self.terrain not in config.IMPASSABLE_TERRAINS

    def move_cost(self) -> float:
        return float(self.spec["move_cost"])

    def defense_bonus(self) -> float:
        bonus = float(self.spec["defense"])
        if self.river:
            bonus += config.RIVER_DEFENSE_BONUS
        return bonus

    def vision_mod(self) -> int:
        return int(self.spec["vision"])

    def yields(self) -> tuple[int, int, int]:
        food, prod, gold = self.spec["yields"]
        if self.resource and self.resource in config.RESOURCE_YIELDS:
            rf, rp, rg = config.RESOURCE_YIELDS[self.resource]
            return food + rf, prod + rp, gold + rg
        return food, prod, gold


@dataclass(frozen=True)
class TerrainGrid:
    width: int
    height: int
    tiles: tuple[tuple[Tile, ...], ...] = field(default_factory=tuple)

    def get(self, x: int, y: int) -> Tile:
        if 0 <= x < self.width and 0 <= y < self.height:
            return self.tiles[y][x]
        raise IndexError(f"tile ({x}, {y}) outside grid {self.width}x{self.height}")

    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def neighbors(self, x: int, y: int, diagonals: bool = True) -> list[tuple[int, int]]:
        steps = [(-1, 0), (1, 0), (0, -1), (0, 1)]
        if diagonals:
            steps += [(-1, -1), (1, -1), (-1, 1), (1, 1)]
        out = []
        for dx, dy in steps:
            nx, ny = x + dx, y + dy
            if self.in_bounds(nx, ny):
                out.append((nx, ny))
        return out

    def all_positions(self) -> Iterator[tuple[int, int]]:
        for y in range(self.height):
            for x in range(self.width):
                yield x, y

    def to_dict(self) -> dict:
        rows = [[self._tile_dict(t) for t in row] for row in self.tiles]
        return {"width": self.width, "height": self.height, "tiles": rows}

    @staticmethod
    def _tile_dict(tile: Tile) -> list:
        return [tile.terrain, 1 if tile.river else 0, tile.resource]

    @classmethod
    def from_dict(cls, data: dict) -> "TerrainGrid":
        width, height = int(data["width"]), int(data["height"])
        tiles = []
        for y, row in enumerate(data["tiles"]):
            grid_row = []
            for x, entry in enumerate(row):
                terrain, river, resource = entry
                grid_row.append(Tile(x=x, y=y, terrain=terrain,
                                     river=bool(river), resource=resource))
            tiles.append(tuple(grid_row))
        return cls(width=width, height=height, tiles=tuple(tiles))
