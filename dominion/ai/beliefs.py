"""BeliefMap: the only legal view of the enemy for the AI planner.

Built from ``core.vision.audited_belief_state`` so planner inputs are a
strict subset of what the faction has actually seen.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class CitySighting:
    x: int
    y: int
    faction_id: str
    turn: int
    city_id: int


@dataclass
class BeliefMap:
    faction_id: str = ""
    turn: int = 0
    own_units: list[int] = field(default_factory=list)
    own_cities: list[int] = field(default_factory=list)
    enemy_units: list[int] = field(default_factory=list)
    enemy_unit_details: dict[int, dict] = field(default_factory=dict)
    enemy_cities: dict[int, CitySighting] = field(default_factory=dict)
    explored: set = field(default_factory=set)
    visible: set = field(default_factory=set)

    @classmethod
    def from_state(cls, state, faction_id: str) -> "BeliefMap":
        from dominion.core.vision import audited_belief_state
        audit = audited_belief_state(state, faction_id)
        beliefs = cls(faction_id=faction_id, turn=state.turn)
        beliefs.explored = set(audit["explored"])
        beliefs.visible = set(audit["visible"])
        beliefs.own_units = list(audit["own_units"])
        beliefs.own_cities = list(audit["own_cities"])
        for uid, x, y, unit_type, turn in audit["units"]:
            beliefs.enemy_units.append(uid)
            beliefs.enemy_unit_details[uid] = {"x": x, "y": y,
                                               "unit_type": unit_type,
                                               "turn": turn}
        for cid, x, y, owner, turn in audit["cities"]:
            beliefs.enemy_cities[cid] = CitySighting(x=x, y=y,
                                                     faction_id=owner,
                                                     turn=turn, city_id=cid)
        return beliefs

    def enemy_city_positions(self) -> list[tuple[int, int]]:
        return [(s.x, s.y) for s in self.enemy_cities.values()]

    def believed_units_at(self, x: int, y: int) -> list[int]:
        return [uid for uid, d in self.enemy_unit_details.items()
                if d["x"] == x and d["y"] == y]

    def decayed(self, current_turn: int) -> bool:
        """Old sightings expire after AI_BELIEF_DECAY turns."""
        cutoff = current_turn - 40
        return all(s.turn >= cutoff for s in self.enemy_cities.values())
