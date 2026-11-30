"""Score formula - explicit, weighted, capped components."""

from __future__ import annotations

from dominion import config


def score_components(state, faction) -> dict[str, float]:
    cities = state.faction_cities(faction.id)
    territory = len({pos for city in cities for pos in city.territory})
    raw = {
        "pop": sum(c.pop for c in cities),
        "cities": len(cities),
        "techs": len(faction.techs),
        "territory": territory,
        "wonders": sum(len(c.wonders) for c in cities),
        "kills": faction.kills,
        "gold": max(0.0, faction.gold),
    }
    out = {}
    for key, weight in config.SCORE_WEIGHTS.items():
        value = min(raw.get(key, 0), config.SCORE_CAPS.get(key, 10 ** 9))
        out[key] = value * weight
    return out


def faction_score(state, faction) -> int:
    return int(round(sum(score_components(state, faction).values())))


def scoreboard(state) -> list[dict]:
    rows = []
    for faction in state.factions.values():
        if faction.is_barbarian:
            continue
        rows.append({"faction": faction.id, "name": faction.name,
                     "score": faction_score(state, faction),
                     "alive": faction.alive})
    return sorted(rows, key=lambda r: (-r["score"], r["faction"]))
