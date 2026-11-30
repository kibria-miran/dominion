"""Strategic unit role assignment: explorer, defender, escort, settler, worker,
strike force, healer, retreat."""

from __future__ import annotations

from dominion import config
from dominion.ai.beliefs import BeliefMap


def assign_roles(state, faction_id: str, beliefs: BeliefMap) -> dict[int, str]:
    """Assign every own unit a role; deterministic and belief-driven only."""
    roles: dict[int, str] = {}
    faction = state.factions[faction_id]
    spec_of = state.content.units

    own = [state.units[uid] for uid in beliefs.own_units if uid in state.units]
    own.sort(key=lambda u: u.id)
    cities = state.faction_cities(faction_id)
    cities.sort(key=lambda c: c.id)

    military = [u for u in own
                if spec_of[u.unit_type]["unit_class"] not in ("civilian",)]
    civilians = [u for u in own
                 if spec_of[u.unit_type]["unit_class"] == "civilian"]

    for unit in own:
        spec = spec_of[unit.unit_type]
        abilities = spec.get("abilities", [])
        if unit.hp < unit.max_hp * config.AI_WOUND_HP_FRAC:
            roles[unit.id] = "retreat"
        elif "improve" in abilities:
            roles[unit.id] = "worker"
        elif "found_city" in abilities:
            roles[unit.id] = "settler"
        elif spec["unit_class"] == "explorer":
            roles[unit.id] = "explorer"
        else:
            roles[unit.id] = None

    settled = sum(1 for role in roles.values() if role == "settler")
    target_cities = config.DIFFICULTY_SETTINGS.get(state.difficulty, {}) \
        .get("settler_target", config.AI_SETTLER_TARGET_CITIES)
    if len(cities) + settled >= target_cities:
        for uid, role in roles.items():
            if role == "settler":
                roles[uid] = "escort"

    guarded = 0
    for unit in own:
        if roles.get(unit.id) is not None:
            continue
        spec = spec_of[unit.unit_type]
        if spec["unit_class"] == "ranged":
            roles[unit.id] = "strike_force" if _war_targets(beliefs) \
                else "defender"
        elif guarded < max(1, len(cities)):
            roles[unit.id] = "defender"
            guarded += 1
        else:
            roles[unit.id] = "strike_force"

    for unit in own:
        if roles.get(unit.id) == "retreat" and unit.hp >= unit.max_hp:
            roles[unit.id] = "defender"
    _ = civilians
    return roles


def _war_targets(beliefs: BeliefMap) -> bool:
    return bool(beliefs.enemy_units or beliefs.enemy_cities)


def healers_first(roles: dict[int, str]) -> bool:
    return "retreat" in roles.values()
