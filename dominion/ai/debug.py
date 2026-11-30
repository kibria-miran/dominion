"""--debug-ai overlay data helpers."""

from __future__ import annotations


def overlay_for(state, faction_id: str) -> dict:
    debug = state.ai_debug.get(faction_id, {})
    return {
        "faction": faction_id,
        "turn": state.turn,
        "goals": debug.get("goals", []),
        "roles": debug.get("roles", {}),
        "threat_map": debug.get("threat_map", {}),
    }


def record_threat_map(controller_state: dict, beliefs) -> dict:
    threats: dict[str, int] = {}
    for sighting in beliefs.enemy_cities.values():
        key = f"{sighting.x},{sighting.y}"
        threats[key] = threats.get(key, 0) + 3
    for detail in beliefs.enemy_unit_details.values():
        key = f"{detail['x']},{detail['y']}"
        threats[key] = threats.get(key, 0) + 1
    controller_state["threat_map"] = threats
    return threats
