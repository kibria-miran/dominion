"""Movement rules, A* pathfinding, and reachable-tiles computation.

All costs depend only on terrain, improvements, roads, and ZOC - never on
hidden enemy state beyond what movement needs (enemy occupation is visible
information to the mover by definition).
"""

from __future__ import annotations

import heapq
from typing import Optional

from dominion import config


def unit_speed_bonus(state, unit) -> float:
    from dominion.core import economy
    bonus = economy.tech_mod_total(state, state.factions[unit.faction_id],
                                   "movement_bonus")
    for promo_id in unit.promotions:
        for promo in config.PROMOTIONS:
            if promo["id"] == promo_id:
                bonus += float(promo["modifiers"].get("movement_bonus", 0.0))
    return bonus


def tile_move_cost(state, unit, x: int, y: int) -> float:
    tile = state.terrain.get(x, y)
    cost = tile.move_cost()
    if tile.terrain in config.WATER_TERRAINS:
        spec = state.content.units[unit.unit_type]
        if spec["domain"] != "sea":
            cost = 1.0
    improvement = state.improvements.get((x, y))
    if improvement == "road":
        cost = min(cost, cost * config.IMPROVEMENTS["road"]["move_modifier"])
    return max(cost, 0.0)


def _tile_occupied_by_enemy(state, unit, x: int, y: int) -> bool:
    for other in state.units_at(x, y):
        if other.faction_id != unit.faction_id:
            rel = state.get_relation(unit.faction_id, other.faction_id)
            if other.faction_id == config.BARBARIAN_FACTION_ID or \
                    rel.state == "war":
                return True
    return False


def _tile_blocked(state, unit, x: int, y: int) -> bool:
    tile = state.terrain.get(x, y)
    spec = state.content.units[unit.unit_type]
    if not tile.passable:
        return True
    if tile.terrain in config.WATER_TERRAINS:
        if spec["domain"] == "sea":
            return False
        return False  # land units may embark onto water
    if spec["domain"] == "sea":
        return True
    return False


def _has_own_road(state, unit, x: int, y: int) -> bool:
    owner = state.tile_owner(x, y)
    return state.improvements.get((x, y)) == "road" and owner == unit.faction_id


def _zoc_blocks(state, unit, x: int, y: int) -> bool:
    if not config.ZOC_STOPS_MOVEMENT:
        return False
    spec = state.content.units[unit.unit_type]
    if spec["unit_class"] in ("civilian",):
        return False
    for nx, ny in state.terrain.neighbors(x, y, True):
        for other in state.units_at(nx, ny):
            if other.faction_id == unit.faction_id:
                continue
            if other.faction_id == config.BARBARIAN_FACTION_ID or \
                    state.is_at_war(unit.faction_id, other.faction_id):
                other_spec = state.content.units[other.unit_type]
                if other_spec["unit_class"] not in ("civilian",) and \
                        other_spec["domain"] == "land":
                    return True
    return False


def _in_zoc(state, unit, x: int, y: int) -> bool:
    return _zoc_blocks(state, unit, x, y)


def reachable_tiles(state, unit) -> dict[tuple[int, int], float]:
    """Tiles reachable with the unit's remaining MP, mapped to move cost.

    The unit's own tile is excluded.  Entering a tile under enemy ZOC ends
    movement (exception: travelling along own roads).
    """
    if unit.mp <= 0:
        return {}
    start = (unit.x, unit.y)
    on_own_road = _has_own_road(state, unit, *start)
    best: dict[tuple[int, int], float] = {start: 0.0}
    heap = [(0.0, start)]
    while heap:
        cost, (x, y) = heapq.heappop(heap)
        if cost > best.get((x, y), float("inf")) or cost > unit.mp + 1e-9:
            continue
        entered_zoc = (x, y) != start and _in_zoc(state, unit, x, y)             and not (on_own_road and _has_own_road(state, unit, x, y))
        if entered_zoc:
            continue  # movement ends on a ZOC tile: do not expand further
        for nx, ny in state.terrain.neighbors(x, y, False):
            if (nx, ny) == start:
                continue
            if _tile_blocked(state, unit, nx, ny):
                continue
            step = tile_move_cost(state, unit, nx, ny)
            new_cost = cost + step
            if new_cost > unit.mp + 1e-9:
                continue
            if new_cost >= best.get((nx, ny), float("inf")):
                continue
            best[(nx, ny)] = new_cost
            if not _tile_occupied_by_enemy(state, unit, nx, ny):
                heapq.heappush(heap, (new_cost, (nx, ny)))
    return {pos: cost for pos, cost in best.items() if pos != start}


def find_path(state, unit, goal: tuple[int, int],
              max_cost: float = 9999.0) -> Optional[list[tuple[int, int]]]:
    """A* over terrain costs; returns tile list including start and goal."""
    start = (unit.x, unit.y)
    if start == goal:
        return [start]
    spec = state.content.units[unit.unit_type]
    open_heap: list[tuple[float, float, tuple[int, int]]] = [(0.0, 0.0, start)]
    g_score: dict[tuple[int, int], float] = {start: 0.0}
    came: dict[tuple[int, int], tuple[int, int]] = {}
    while open_heap:
        _f, cost, current = heapq.heappop(open_heap)
        if current == goal:
            path = [current]
            while current in came:
                current = came[current]
                path.append(current)
            path.reverse()
            return path
        if cost > g_score.get(current, float("inf")):
            continue
        for nx, ny in state.terrain.neighbors(current[0], current[1], False):
            if _tile_blocked(state, unit, nx, ny):
                continue
            if (nx, ny) != goal and _tile_occupied_by_enemy(state, unit, nx, ny):
                continue
            step = tile_move_cost(state, unit, nx, ny)
            new_cost = cost + step
            if new_cost > max_cost:
                continue
            if new_cost < g_score.get((nx, ny), float("inf")):
                g_score[(nx, ny)] = new_cost
                came[(nx, ny)] = current
                heuristic = max(abs(nx - goal[0]), abs(ny - goal[1]))
                heapq.heappush(open_heap,
                               (new_cost + heuristic, new_cost, (nx, ny)))
    return None


def path_cost(state, unit, path: list[tuple[int, int]]) -> float:
    total = 0.0
    for i in range(1, len(path)):
        total += tile_move_cost(state, unit, path[i][0], path[i][1])
    return total


class PathCache:
    """Per-(unit_class, faction) cost-map cache and region graph holder."""

    def __init__(self) -> None:
        self.cost_maps: dict[tuple[str, str], dict] = {}
        self.paths: dict[tuple[str, str, int, int], Optional[list[tuple[int, int]]]] = {}

    def clear(self) -> None:
        self.cost_maps.clear()
        self.paths.clear()

    def get_path(self, state, unit, goal: tuple[int, int]):
        key = (unit.faction_id, unit.unit_type, goal[0], goal[1])
        if key not in self.paths:
            self.paths[key] = find_path(state, unit, goal)
        return self.paths[key]
