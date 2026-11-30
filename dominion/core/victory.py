"""Victory checks: domination, science, culture, score."""

from __future__ import annotations

from dominion import config
from dominion.core import score as score_mod


def check_elimination(state, faction_id: str) -> None:
    """A faction with no cities and no settlers is eliminated."""
    faction = state.factions.get(faction_id)
    if faction is None or not faction.alive or faction.is_barbarian:
        return
    if state.faction_cities(faction_id):
        return
    if any(state.content.units[u.unit_type]["unit_class"] == "civilian"
           and state.content.units[u.unit_type].get("abilities")
           for u in state.faction_units(faction_id)):
        return
    if any(u.unit_type == "settler" for u in state.faction_units(faction_id)):
        return
    faction.alive = False
    state.add_log(f"{faction.name} has been eliminated!")
    for other in state.factions.values():
        if other.is_barbarian or other.id == faction_id:
            continue
        rel = state.get_relation(other.id, faction_id)
        if rel.state in ("war", "peace", "alliance"):
            rel.state = "peace"
    _maybe_domination(state)


def _maybe_domination(state) -> None:
    capitals = state.original_capitals
    contenders = [fid for fid, cid in capitals.items()
                  if state.factions.get(fid, None) and not state.factions[fid].is_barbarian]
    if not contenders:
        return
    if len(contenders) < 2:
        return
    holders = set()
    for fid in contenders:
        city = state.cities.get(capitals[fid])
        if city is None or state.factions[city.faction_id].is_barbarian:
            return
        holders.add(city.faction_id)
    if len(holders) == 1:
        _finish(state, next(iter(holders)), "domination")


def _finish(state, winner: str, victory_type: str) -> None:
    state.game_over = True
    state.winner = winner
    state.victory_type = victory_type


def check_victory(state) -> None:
    if state.game_over:
        return
    _maybe_domination(state)
    if state.game_over:
        return
    for faction in state.factions.values():
        if faction.is_barbarian or not faction.alive:
            continue
        if _science_victory(state, faction):
            _finish(state, faction.id, "science")
            return
        if _culture_victory(state, faction):
            _finish(state, faction.id, "culture")
            return
    if state.turn >= state.max_turns:
        best = max((f for f in state.factions.values()
                    if not f.is_barbarian and f.alive),
                   key=lambda f: (score_mod.faction_score(state, f), f.id),
                   default=None)
        if best is not None:
            _finish(state, best.id, "score")


def _science_victory(state, faction) -> bool:
    if not faction.science_project_done:
        return False
    from dominion.core.research import is_final_tech
    for tech_id in faction.techs:
        if is_final_tech(state, tech_id):
            return True
    return False


def _culture_victory(state, faction) -> bool:
    target = config.map_culture_target(state.map_size,
                                       len(state.factions) - 1)
    wonders = sum(len(c.wonders) for c in state.faction_cities(faction.id))
    return faction.culture_total >= target and \
        wonders >= config.CULTURE_VICTORY_WONDERS
