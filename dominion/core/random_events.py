"""Random events: triggers, pending choices, and effect application."""

from __future__ import annotations

from typing import Optional

from dominion import config
from dominion.core.entities import Faction


def _eligible_events(state, faction: Faction) -> list[dict]:
    from dominion.core.research import current_era
    era = current_era(state, faction)
    eligible = []
    for event in state.content.events.values():
        if int(event.get("min_era", 1)) <= era:
            eligible.append(event)
    return eligible


def maybe_trigger_event(state, faction: Faction) -> Optional[dict]:
    """Roll for an event; humans get a pending choice, AIs auto-resolve."""
    if state.turn - state.last_event_turn < config.EVENT_COOLDOWN:
        return None
    if not _eligible_events(state, faction):
        return None
    if state.rng.random() >= config.EVENT_CHANCE:
        return None
    event = state.rng.choice(_eligible_events(state, faction))
    payload = {
        "faction_id": faction.id,
        "event_id": event["id"],
        "title": event["title"],
        "description": event["description"],
        "choices": [dict(c) for c in event["choices"]],
    }
    if faction.is_human:
        state.pending_event = payload
        state.add_log(f"Event: {event['title']}")
    else:
        index = state.rng.randbelow(len(payload["choices"]))
        apply_event_choice(state, payload, index)
    state.last_event_turn = state.turn
    return payload


def apply_event_choice(state, event: dict, choice_index: int) -> dict:
    faction = state.factions[event["faction_id"]]
    choice = event["choices"][choice_index]
    effects = choice.get("effects", {})
    first_city = state.faction_cities(faction.id)[0] \
        if state.faction_cities(faction.id) else None

    if "gold" in effects:
        faction.gold = max(0.0, faction.gold + float(effects["gold"]))
    if "science" in effects:
        faction.science_stored += float(effects["science"])
    if "culture" in effects:
        faction.culture_total += float(effects["culture"])
    if "food" in effects and first_city is not None:
        first_city.food_bucket += float(effects["food"])
    if "prod" in effects and first_city is not None:
        if first_city.queue:
            first_city.queue[0].progress += float(effects["prod"])
    if "happiness" in effects and first_city is not None:
        first_city.happiness += float(effects["happiness"])
    if "population" in effects and first_city is not None:
        first_city.pop = max(1, first_city.pop + int(effects["population"]))
    if "unit_xp" in effects:
        for unit in state.faction_units(faction.id):
            from dominion.core import combat
            combat.grant_xp(unit, int(effects["unit_xp"]))
    if "unit" in effects and first_city is not None:
        if effects["unit"] in state.content.units:
            state.spawn_unit(effects["unit"], faction.id, first_city.x,
                             first_city.y)
    if "tech" in effects and effects["tech"] in state.content.techs:
        if effects["tech"] not in faction.techs:
            faction.techs.append(effects["tech"])
    if "diplomacy" in effects:
        for rel in state.relations.values():
            if faction.id in (rel.a, rel.b) and rel.met:
                rel.adjust(int(effects["diplomacy"]),
                           f"event: {event['title']}")

    state.add_log(f"{faction.name}: {event['title']} - {choice['label']}")
    if state.pending_event and state.pending_event.get("faction_id") == faction.id:
        state.pending_event = None
    return {"applied": choice["label"]}


def resolve_pending_event(state, choice_index: int) -> dict:
    if not state.pending_event:
        return {"applied": None}
    index = max(0, min(choice_index, len(state.pending_event["choices"]) - 1))
    return apply_event_choice(state, state.pending_event, index)
