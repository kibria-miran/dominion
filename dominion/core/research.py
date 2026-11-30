"""Technology DAG: availability, progress, completion."""

from __future__ import annotations

from dominion import config
from dominion.core.entities import Faction


def available_techs(state, faction: Faction) -> list[str]:
    """Techs that can be researched now, cheapest first (deterministic)."""
    known = set(faction.techs)
    out = []
    for tid, tech in state.content.techs.items():
        if tid in known:
            continue
        if all(p in known for p in tech["prereqs"]):
            out.append(tid)
    return sorted(out, key=lambda t: (state.content.techs[t]["cost"], t))


def tech_era(state, tech_id: str) -> int:
    return int(state.content.techs[tech_id]["era"])


def is_final_tech(state, tech_id: str) -> bool:
    for tech in state.content.techs.values():
        if tech_id in tech["prereqs"]:
            return False
    return True


def final_techs(state) -> list[str]:
    return sorted(tid for tid in state.content.techs if is_final_tech(state, tid))


def research_progress_needed(state, faction: Faction, tech_id: str) -> float:
    from dominion.core.economy import tech_cost
    return tech_cost(state, faction, tech_id)


def advance_research(state, faction: Faction, science: float) -> dict:
    """Add science to the faction's current tech; complete when funded."""
    completed = {}
    if faction.current_tech is None:
        faction.science_stored += science
        return completed
    needed = research_progress_needed(state, faction, faction.current_tech)
    faction.science_stored += science
    if faction.science_stored >= needed:
        completed = complete_tech(state, faction, faction.current_tech)
        faction.science_stored -= needed
        if faction.science_stored < 0:
            faction.science_stored = 0.0
    return completed


def complete_tech(state, faction: Faction, tech_id: str) -> dict:
    tech = state.content.techs[tech_id]
    faction.techs.append(tech_id)
    faction.current_tech = None
    state.bus.publish("TechResearched", {"faction": faction.id, "tech": tech_id})
    state.add_log(f"{faction.name} discovers {tech['name']}.")
    era = tech["era"]
    if era >= config.TECH_ERA_COUNT and is_final_tech(state, tech_id):
        pass
    return {"tech": tech_id, "era": era}


def current_era(state, faction: Faction) -> int:
    if not faction.techs:
        return 1
    return max(int(state.content.techs[t]["era"]) for t in faction.techs)


def techs_of_era(state, era: int) -> list[str]:
    return sorted(t for t, tech in state.content.techs.items()
                  if int(tech["era"]) == era)


def can_trade_tech(state, giver: Faction, receiver: Faction, tech_id: str) -> tuple[bool, str]:
    if tech_id not in giver.techs:
        return False, "you do not know that technology"
    if tech_id in receiver.techs:
        return False, "already known"
    giver_era = current_era(state, giver)
    receiver_era = current_era(state, receiver)
    if int(state.content.techs[tech_id]["era"]) > min(giver_era, receiver_era) + \
            config.SCIENCE_MIN_ERA_TRADE_GAP:
        return False, "too advanced to trade"
    pair_key = f"{giver.id}|{receiver.id}" if giver.id < receiver.id else \
        f"{receiver.id}|{giver.id}"
    era = int(state.content.techs[tech_id]["era"])
    traded = state.get_relation(giver.id, receiver.id).techs_traded
    if traded.get(str(era), 0) >= config.TECH_TRADE_MAX_PER_ERA:
        return False, "trade limit reached for this era"
    return True, ""
