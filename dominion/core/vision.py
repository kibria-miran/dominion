"""Per-faction fog of war: explored / remembered / visible.

Terrain is never mixed with fog; vision state lives here only.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from dominion import config
from dominion.core.entities import City, Unit


@dataclass
class FactionVision:
    faction_id: str
    explored: set[tuple[int, int]] = field(default_factory=set)
    visible: set[tuple[int, int]] = field(default_factory=set)
    city_memory: dict[tuple[int, int], int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "faction_id": self.faction_id,
            "explored": sorted([list(p) for p in self.explored]),
            "visible": sorted([list(p) for p in self.visible]),
            "city_memory": {f"{x},{y}": turn for (x, y), turn in self.city_memory.items()},
        }

    @classmethod
    def from_dict(cls, data: dict) -> "FactionVision":
        return cls(
            faction_id=data.get("faction_id", ""),
            explored={(int(p[0]), int(p[1])) for p in data.get("explored", [])},
            visible={(int(p[0]), int(p[1])) for p in data.get("visible", [])},
            city_memory={ (int(k.split(",")[0]), int(k.split(",")[1])): int(v)
                          for k, v in data.get("city_memory", {}).items() },
        )


def unit_vision_radius(state, unit: Unit) -> int:
    radius = int(state.content.units[unit.unit_type]["vision"])
    tile = state.terrain.get(unit.x, unit.y)
    radius += tile.vision_mod()
    radius += int(_faction_modifier_total(state, unit.faction_id, "vision_bonus"))
    for promo_id in unit.promotions:
        for promo in config.PROMOTIONS:
            if promo["id"] == promo_id:
                radius += int(promo["modifiers"].get("vision_bonus", 0))
    return max(1, radius)


def city_vision_radius(state, city: City) -> int:
    radius = 2
    radius += int(_faction_modifier_total(state, city.faction_id, "vision_bonus"))
    return max(1, radius)


def _faction_modifier_total(state, faction_id: str, key: str) -> float:
    faction = state.factions[faction_id]
    total = 0.0
    for tech_id in faction.techs:
        mods = state.content.techs.get(tech_id, {}).get("modifiers", {})
        total += float(mods.get(key, 0.0))
    return total


def recompute_vision(state, faction_id: str) -> None:
    """Recompute visible/explored for one faction from its units and cities."""
    vision = state.visions[faction_id]
    if state.factions[faction_id].is_barbarian:
        return
    visible: set[tuple[int, int]] = set()
    for unit in state.faction_units(faction_id):
        radius = unit_vision_radius(state, unit)
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                x, y = unit.x + dx, unit.y + dy
                if dx * dx + dy * dy <= radius * radius and \
                        state.terrain.in_bounds(x, y):
                    visible.add((x, y))
    for city in state.faction_cities(faction_id):
        radius = city_vision_radius(state, city)
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                x, y = city.x + dx, city.y + dy
                if dx * dx + dy * dy <= radius * radius and \
                        state.terrain.in_bounds(x, y):
                    visible.add((x, y))
    vision.visible = visible
    vision.explored |= visible
    for city in state.cities.values():
        if city.faction_id != faction_id and (city.x, city.y) in visible:
            vision.city_memory[(city.x, city.y)] = state.turn
    state.vision_dirty = False


def recompute_all_visions(state) -> None:
    for faction_id in state.visions:
        recompute_vision(state, faction_id)


def audited_belief_state(state, faction_id: str) -> dict:
    """Return exactly what a faction is allowed to know (no-cheat proof).

    Everything the planner reads about *others* must come from this snapshot.
    """
    vision = state.visions[faction_id]
    own_units = sorted(u.id for u in state.faction_units(faction_id))
    own_cities = sorted(c.id for c in state.faction_cities(faction_id))
    units = []
    for uid, unit in state.units.items():
        if unit.faction_id == faction_id:
            continue
        if (unit.x, unit.y) in vision.visible:
            units.append((uid, unit.x, unit.y, unit.unit_type, state.turn))
    cities = []
    for cid, city in state.cities.items():
        if city.faction_id == faction_id:
            continue
        pos = (city.x, city.y)
        if pos in vision.visible:
            cities.append((cid, city.x, city.y, city.faction_id, state.turn))
        elif pos in vision.city_memory:
            cities.append((cid, city.x, city.y, city.faction_id,
                           vision.city_memory[pos]))
    return {
        "explored": set(vision.explored),
        "visible": set(vision.visible),
        "units": units,
        "cities": cities,
        "own_units": own_units,
        "own_cities": own_cities,
    }
