"""Relations, war/peace, treaties, tribute, and AI refusal reasons."""

from __future__ import annotations

from dominion import config
from dominion.core.entities import Faction


def relation_key(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a < b else (b, a)


def declare_war(state, faction: Faction, target: Faction) -> None:
    rel = state.get_relation(faction.id, target.id)
    rel.met = True
    rel.state = "war"
    rel.war_turns = 0
    rel.peace_cooldown = 0
    rel.adjust(config.RELATION_DECLARATION_PENALTY,
               f"{faction.name} declared war")
    state.add_log(f"{faction.name} declares war on {target.name}!")
    state.bus.publish("WarDeclared", {"from": faction.id, "to": target.id})
    for other in state.factions.values():
        if other.id in (faction.id, target.id) or other.is_barbarian:
            continue
        other_rel = state.get_relation(other.id, target.id)
        if other_rel.state == "war":
            mine = state.get_relation(faction.id, other.id)
            mine.met = True
            mine.adjust(config.RELATION_SHARED_ENEMY,
                        f"shared enemy: {target.name}")


def make_peace(state, faction: Faction, target: Faction) -> bool:
    rel = state.get_relation(faction.id, target.id)
    if rel.state != "war":
        return False
    rel.state = "peace"
    rel.war_turns = 0
    rel.peace_cooldown = config.RELATION_DECAY_INTERVAL * 2
    rel.adjust(-5, "peace signed")
    for other in state.factions.values():
        if other.is_barbarian or other.id in (faction.id, target.id):
            continue
        if state.get_relation(other.id, target.id).state == "war":
            continue
    state.add_log(f"{faction.name} and {target.name} sign a peace treaty.")
    state.bus.publish("PeaceMade", {"a": faction.id, "b": target.id})
    return True


def break_alliances_of(state, peace_maker: str, other: str) -> None:
    """Unilateral peace dissolves allied partnerships with a penalty."""
    for fid, faction in state.factions.items():
        if fid in (peace_maker, other) or faction.is_barbarian:
            continue
        rel = state.get_relation(fid, peace_maker)
        if rel.state == "alliance" and \
                state.get_relation(fid, other).state == "war":
            rel.state = "peace"
            rel.open_borders = False
            rel.adjust(config.ALLIANCE_PEACE_BREAK_PENALTY,
                       f"{peace_maker} made unilateral peace")
            state.add_log(f"{faction.name} dissolves the alliance with "
                          f"{state.factions[peace_maker].name}.")


def decay_relations(state) -> None:
    if state.turn % config.RELATION_DECAY_INTERVAL != 0:
        return
    for rel in state.relations.values():
        if rel.score > 0:
            rel.score = max(0, rel.score - config.RELATION_DECAY_STEP)
        elif rel.score < 0:
            rel.score = min(0, rel.score + config.RELATION_DECAY_STEP)


def update_border_tension(state) -> None:
    for rel in state.relations.values():
        if not rel.met or rel.state == "war":
            continue
        a, b = rel.a, rel.b
        if a not in state.factions or b not in state.factions:
            continue
        tension = _border_tension(state, a, b)
        if tension:
            rel.adjust(-tension, "border tension")


def _border_tension(state, a: str, b: str) -> int:
    tension = 0
    a_cities = state.faction_cities(a)
    for city in a_cities:
        for nx, ny in state.terrain.neighbors(city.x, city.y, True):
            if state.tile_owner(nx, ny) == b:
                tension += config.RELATION_BORDER_TENSION
                break
    return tension


def strength_ratio_opinion(state, a: str, b: str) -> int:
    """Stronger civilizations look threatening to the weaker one."""
    a_power = sum(state.content.units[u.unit_type]["attack"]
                  + state.content.units[u.unit_type]["defense"]
                  for u in state.faction_units(a))
    b_power = sum(state.content.units[u.unit_type]["attack"]
                  + state.content.units[u.unit_type]["defense"]
                  for u in state.faction_units(b))
    if b_power == 0:
        return 0
    ratio = a_power / b_power
    if ratio > 1.5:
        return -int(config.RELATION_STRENGTH_RATIO_WEIGHT * (ratio - 1.5))
    return 0


def ai_considers_peace(state, faction: Faction, target: Faction) -> tuple[bool, str]:
    rel = state.get_relation(faction.id, target.id)
    if rel.peace_cooldown > 0:
        return False, "the war is too fresh"
    if rel.score >= config.RELATION_PEACE_ACCEPT:
        return True, "this war profits us nothing"
    weariness = faction.war_weariness.get(target.id, 0.0)
    if weariness > 5:
        return True, "our people tire of this war"
    return False, "we will press the attack"


def ai_considers_alliance(state, faction: Faction, target: Faction) -> tuple[bool, str]:
    rel = state.get_relation(faction.id, target.id)
    if rel.state == "alliance":
        return False, "we are already allies"
    if rel.state == "war":
        return False, "we are at war"
    if rel.score < 40:
        return False, "we do not yet trust your intentions"
    return True, "an alliance serves us both"


def ai_demand_tribute_response(state, faction: Faction, target: Faction,
                               amount: int) -> tuple[bool, str]:
    rel = state.get_relation(faction.id, target.id)
    my_power = sum(state.content.units[u.unit_type]["attack"]
                   for u in state.faction_units(faction.id))
    their_power = sum(state.content.units[u.unit_type]["attack"]
                      for u in state.faction_units(target.id))
    if their_power > my_power * 1.3:
        if target.gold >= amount:
            return True, "we cannot afford another war"
        return False, "our treasury is empty; take nothing"
    return False, "your threats mean nothing to us"


def demand_tribute(state, demander: str, target: str, amount: int) -> dict:
    target_f = state.factions[target]
    rel = state.get_relation(demander, target)
    rel.met = True
    accepted, reason = ai_demand_tribute_response(state, state.factions[demander],
                                                  target_f, amount)
    if accepted:
        target_f.gold -= amount
        state.factions[demander].gold += amount
        rel.adjust(-config.RELATION_DEMAND_TRIBUTE, "demanded tribute")
        state.add_log(f"{state.factions[demander].name} extorts {amount} gold "
                      f"from {target_f.name}.")
    else:
        rel.adjust(-config.RELATION_DEMAND_TRIBUTE // 2,
                   f"humiliated by a demand: {reason}")
        state.add_log(f"{target_f.name} refuses tribute: {reason}")
    return {"accepted": accepted, "reason": reason}


def denounce(state, faction_id: str, target: str) -> None:
    rel = state.get_relation(faction_id, target)
    rel.met = True
    rel.adjust(config.RELATION_DENOUNCE,
               f"denounced by {state.factions[faction_id].name}")
    state.add_log(f"{state.factions[faction_id].name} denounces "
                  f"{state.factions[target].name}.")


def set_open_borders(state, a: str, b: str, enabled: bool) -> None:
    rel = state.get_relation(a, b)
    rel.met = True
    rel.open_borders = enabled
    if enabled:
        rel.adjust(config.RELATION_OPEN_BORDERS * 3, "open borders agreement")
    else:
        rel.adjust(-2, "closed borders")
    state.add_log(f"Open borders between {state.factions[a].name} and "
                  f"{state.factions[b].name}: {enabled}")


def form_alliance(state, a: str, b: str) -> bool:
    rel = state.get_relation(a, b)
    if rel.state == "war":
        return False
    rel.met = True
    rel.state = "alliance"
    rel.open_borders = True
    rel.adjust(15, "alliance formed")
    state.add_log(f"{state.factions[a].name} and {state.factions[b].name} "
                  "form an alliance.")
    return True


def can_enter_territory(state, unit, faction_id: str, x: int, y: int) -> bool:
    owner = state.tile_owner(x, y)
    if owner is None or owner == unit.faction_id:
        return True
    if owner == config.BARBARIAN_FACTION_ID:
        return True
    spec = state.content.units[unit.unit_type]
    rel = state.get_relation(unit.faction_id, owner)
    if rel.state == "war":
        return True
    if rel.open_borders:
        return True
    return spec["unit_class"] in ("explorer", "civilian")
