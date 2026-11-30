"""Combat math: strength, win probability, resolution, XP, promotions."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from dominion import config
from dominion.core.entities import City, Unit


@dataclass
class StrengthBreakdown:
    base: float = 0.0
    terrain: float = 0.0
    fortify: float = 0.0
    veteran: float = 0.0
    flank: float = 0.0
    tech: float = 0.0
    other: float = 0.0
    hp_factor: float = 1.0
    total: float = 0.0
    parts: dict = field(default_factory=dict)


def _unit_modifiers(state, unit: Unit) -> dict[str, float]:
    total: dict[str, float] = {}
    faction = state.factions[unit.faction_id]
    for tech_id in faction.techs:
        mods = state.content.techs.get(tech_id, {}).get("modifiers", {})
        for key, value in mods.items():
            total[key] = total.get(key, 0.0) + float(value)
    for promo_id in unit.promotions:
        for promo in config.PROMOTIONS:
            if promo["id"] == promo_id:
                for key, value in promo["modifiers"].items():
                    total[key] = total.get(key, 0.0) + float(value)
    return total


def _flank_bonus(state, unit: Unit, defender_pos: tuple[int, int]) -> float:
    """+15% per friendly military unit adjacent to the defender, cap +30%."""
    count = 0
    for nx, ny in state.terrain.neighbors(defender_pos[0], defender_pos[1], True):
        for other in state.units_at(nx, ny):
            if other.id == unit.id or other.faction_id != unit.faction_id:
                continue
            spec = state.content.units[other.unit_type]
            if spec["unit_class"] not in ("civilian",):
                count += 1
    return min(config.FLANK_CAP, count * config.FLANK_BONUS)


def compute_unit_strength(state, unit: Unit, is_attack: bool = False,
                          defender_pos: tuple[int, int] | None = None) -> StrengthBreakdown:
    spec = state.content.units[unit.unit_type]
    base = float(spec["attack"] if is_attack else spec["defense"])
    mods = _unit_modifiers(state, unit)

    terrain_bonus = 0.0
    if not is_attack:
        tile = state.terrain.get(unit.x, unit.y)
        terrain_bonus = tile.defense_bonus()
        if unit.embarked:
            terrain_bonus -= config.EMBARK_DEFENSE_PENALTY

    fortify = 0.0
    if not is_attack and unit.fortified_turns > 0:
        fortify = min(config.FORTIFY_BONUS_CAP,
                      config.FORTIFY_INSTANT_BONUS
                      + (unit.fortified_turns - 1) * config.FORTIFY_BONUS_PER_TURN)

    veteran = unit.level * config.VETERAN_BONUS_PER_LEVEL

    flank = 0.0
    if is_attack and defender_pos is not None:
        flank = _flank_bonus(state, unit, defender_pos)

    tech_bonus = mods.get("combat_bonus", 0.0)
    tech_bonus += mods.get("attack_bonus" if is_attack else "defense_bonus", 0.0)

    hp_factor = 0.5 + 0.5 * (unit.hp / max(1, unit.max_hp))
    multiplier = 1.0 + terrain_bonus + fortify + veteran + flank + tech_bonus
    total = max(0.1, base * max(0.1, multiplier) * hp_factor)

    faction = state.factions.get(unit.faction_id)
    if faction is not None:
        from dominion.core.economy import apply_difficulty_combat
        total = apply_difficulty_combat(state, faction, total)

    return StrengthBreakdown(
        base=base, terrain=terrain_bonus, fortify=fortify, veteran=veteran,
        flank=flank, tech=tech_bonus, hp_factor=hp_factor, total=total,
        parts=dict(mods),
    )


def compute_city_strength(state, city: City) -> StrengthBreakdown:
    base = config.CITY_BASE_DEFENSE + city.pop * 0.5
    buildings = 0.0
    for item_id in list(city.buildings) + list(city.wonders):
        entry = state.content.buildings.get(item_id) \
            or state.content.wonders.get(item_id) or {}
        buildings += float(entry.get("effects", {}).get("city_defense", 0.0))
    tech = 0.0
    faction = state.factions[city.faction_id]
    for tech_id in faction.techs:
        mods = state.content.techs.get(tech_id, {}).get("modifiers", {})
        tech += float(mods.get("city_defense", 0.0))
    garrison = 0.0
    for unit in state.units_at(city.x, city.y):
        if unit.faction_id == city.faction_id:
            spec = state.content.units[unit.unit_type]
            if spec["unit_class"] not in ("civilian",):
                garrison = max(garrison,
                               compute_unit_strength(state, unit,
                                                     is_attack=False).total
                               * config.CITY_GARRISON_STRENGTH_FRAC)
    hp_factor = 0.5 + 0.5 * (city.hp / max(1, city.max_hp))
    total = (base * (1.0 + buildings + tech) + garrison) * hp_factor
    return StrengthBreakdown(base=base, tech=buildings + tech, other=garrison,
                             hp_factor=hp_factor, total=max(1.0, total))


def compute_win_probability(attacker_strength: float,
                            defender_strength: float) -> float:
    a = max(attacker_strength, 0.0)
    d = max(defender_strength, 0.0)
    denominator = max(a, d, 1e-9)
    p = 1.0 / (1.0 + math.exp(-config.COMBAT_K * (a - d) / denominator))
    return max(config.COMBAT_WIN_PROB_MIN,
               min(config.COMBAT_WIN_PROB_MAX, p))


def _round_damage(strength: float, opposing: float, target_max_hp: int) -> int:
    base = config.COMBAT_BASE_DAMAGE * strength / max(1.0, opposing)
    lo = config.DAMAGE_MIN_FRAC * config.COMBAT_BASE_DAMAGE
    hi = config.DAMAGE_MAX_FRAC * config.COMBAT_BASE_DAMAGE
    return int(max(lo, min(hi, base)) * target_max_hp / 100.0)


def unit_can_attack(state, unit: Unit) -> tuple[bool, str]:
    spec = state.content.units[unit.unit_type]
    if spec["unit_class"] == "civilian":
        return False, "Civilian units cannot attack"
    if spec["attack"] <= 0:
        return False, "Unit has no attack strength"
    if unit.embarked:
        return False, "Embarked units cannot attack"
    if unit.hp <= 0:
        return False, "Unit is dead"
    if spec["unit_class"] == "ranged" and unit.ranged_attacked_this_turn:
        return False, "Unit has already made its ranged attack this turn"
    return True, ""


def grant_xp(unit: Unit, amount: int) -> bool:
    """Add XP; returns True when a new level (promotion) was earned."""
    unit.xp += int(amount)
    leveled = False
    while unit.level < len(config.XP_PER_LEVEL) and \
            unit.xp >= config.XP_PER_LEVEL[unit.level]:
        unit.level += 1
        leveled = True
    return leveled


def refresh_promotion_choices(unit: Unit) -> None:
    if unit.level <= len(unit.promotions) or \
            len(unit.promotions) >= config.MAX_PROMOTIONS:
        unit.promotion_choices = []
        return
    taken = set(unit.promotions)
    choices = []
    for promo in config.PROMOTIONS:
        if promo["id"] in taken:
            continue
        choices.append(promo["id"])
        if len(choices) == 3:
            break
    unit.promotion_choices = choices


def apply_promotion(unit: Unit, promo_id: str) -> bool:
    valid = any(p["id"] == promo_id for p in config.PROMOTIONS)
    if not valid or promo_id not in unit.promotion_choices:
        return False
    unit.promotions.append(promo_id)
    unit.promotion_choices = []
    return True


def expected_preview(state, attacker: Unit,
                     target_pos: tuple[int, int]) -> dict:
    """Attack preview: win %, expected HP losses, modifier breakdown."""
    defender, city = _pick_defender(state, attacker, target_pos)
    atk = compute_unit_strength(state, attacker, is_attack=True,
                                defender_pos=target_pos)
    if city is not None and defender is None:
        deff = compute_city_strength(state, city)
    elif defender is not None:
        deff = compute_unit_strength(state, defender, is_attack=False)
    else:
        return {"win_prob": 0.0, "error": "no target"}
    win = compute_win_probability(atk.total, deff.total)
    atk_dmg = _round_damage(atk.total, deff.total,
                            city.max_hp if defender is None else defender.max_hp)
    deff_dmg = _round_damage(deff.total, atk.total, attacker.max_hp)
    rounds = config.COMBAT_ROUNDS
    return {
        "win_prob": win,
        "attacker_expected_hp_loss": min(attacker.hp, deff_dmg * rounds // 2),
        "defender_expected_hp_loss": min(
            (city.hp if defender is None else defender.hp),
            atk_dmg * rounds * 2 // 3),
        "defender_dies": atk_dmg * rounds >= (city.hp if defender is None
                                              else defender.hp),
        "attacker": {"base": atk.base, "terrain": atk.terrain,
                     "fortify": atk.fortify, "veteran": atk.veteran,
                     "flank": atk.flank, "tech": atk.tech,
                     "total": round(atk.total, 2)},
        "defender": {"base": deff.base, "terrain": deff.terrain,
                     "fortify": deff.fortify, "veteran": deff.veteran,
                     "flank": deff.flank, "tech": deff.tech,
                     "total": round(deff.total, 2)},
    }


def _pick_defender(state, attacker: Unit, target_pos: tuple[int, int]):
    city = state.city_at(*target_pos)
    units = [u for u in state.units_at(*target_pos)
             if u.faction_id != attacker.faction_id]
    defender = None
    if units:
        spec_of = lambda u: state.content.units[u.unit_type]
        military = [u for u in units if spec_of(u)["unit_class"] != "civilian"]
        pool = military or units
        defender = max(pool, key=lambda u: compute_unit_strength(
            state, u, is_attack=False).total)
    return defender, city


def resolve_attack(state, attacker: Unit, target_pos: tuple[int, int]) -> dict:
    """Resolve one attack over up to COMBAT_ROUNDS using the state RNG."""
    defender, city = _pick_defender(state, attacker, target_pos)
    atk = compute_unit_strength(state, attacker, is_attack=True,
                                defender_pos=target_pos)
    spec = state.content.units[attacker.unit_type]
    ranged = spec["unit_class"] == "ranged"

    result: dict = {"attacker_id": attacker.id}
    if city is not None and defender is None:
        result.update(_attack_city(state, attacker, city, atk, ranged))
        return result
    if defender is None:
        raise ValueError("no defender")

    deff = compute_unit_strength(state, defender, is_attack=False)
    def_is_ranged = state.content.units[defender.unit_type]["unit_class"] == "ranged"
    counter_frac = config.RANGED_COUNTER_FRAC if ranged else 1.0

    atk_hp_start, def_hp_start = attacker.hp, defender.hp
    for _round in range(config.COMBAT_ROUNDS):
        if attacker.hp <= 0 or defender.hp <= 0:
            break
        win = compute_win_probability(atk.total, deff.total)
        if state.rng.random() < win:
            defender.hp -= _round_damage(atk.total, deff.total, defender.max_hp)
        else:
            counter = int(_round_damage(deff.total, atk.total, attacker.max_hp)
                          * counter_frac)
            attacker.hp -= counter
    attacker.hp = max(0, attacker.hp)
    defender.hp = max(0, defender.hp)

    attacker_died = attacker.hp <= 0
    defender_died = defender.hp <= 0
    if defender_died:
        _remove_unit(state, defender, killer=attacker)
    if attacker_died:
        _remove_unit(state, attacker, killer=defender)
    else:
        grant_xp(attacker, config.XP_PER_ATTACK + (config.XP_KILL_BONUS
                                                   if defender_died else 0))
        attacker.mp = 0.0
        attacker.ranged_attacked_this_turn = ranged
        refresh_promotion_choices(attacker)
    if defender_died:
        defender = None
    if not attacker_died:
        pass
    result.update({
        "attacker_hp": attacker.hp if not attacker_died else 0,
        "defender_hp": 0 if defender_died else (defender.hp if defender else 0),
        "attacker_died": attacker_died,
        "defender_died": defender_died,
    })
    _ = (atk_hp_start, def_hp_start, def_is_ranged)
    return result


def _attack_city(state, attacker: Unit, city: City, atk, ranged: bool) -> dict:
    deff = compute_city_strength(state, city)
    counter_frac = config.RANGED_COUNTER_FRAC if ranged else 1.0
    city_hp_start = city.hp
    attacker_hp_start = attacker.hp
    for _round in range(config.COMBAT_ROUNDS):
        if attacker.hp <= 0 or city.hp <= 0:
            break
        win = compute_win_probability(atk.total, deff.total)
        if state.rng.random() < win:
            city.hp -= _round_damage(atk.total, deff.total, city.max_hp)
        else:
            attacker.hp -= int(_round_damage(deff.total, atk.total,
                                             attacker.max_hp) * counter_frac)
    attacker.hp = max(0, attacker.hp)
    city.hp = max(0, city.hp)
    captured = city.hp <= 0
    attacker_died = attacker.hp <= 0
    result = {"attacker_hp": attacker.hp, "city_hp": city.hp,
              "attacker_died": attacker_died}
    if captured:
        result["city_captured"] = _capture_city(state, attacker, city)
    if attacker_died:
        _remove_unit(state, attacker, killer=None)
    else:
        grant_xp(attacker, config.XP_PER_ATTACK)
        attacker.mp = 0.0
        attacker.ranged_attacked_this_turn = ranged
        refresh_promotion_choices(attacker)
    _ = (city_hp_start, attacker_hp_start)
    return result


def _capture_city(state, attacker: Unit, city: City) -> int:
    new_faction = attacker.faction_id
    old_faction = state.factions[city.faction_id]
    city.faction_id = new_faction
    city.hp = max(1, int(city.max_hp * config.CITY_CAPTURE_HP_FRAC))
    city.queue = []
    city.rush_buys_this_turn = 0
    city.buildings = [b for b in city.buildings if b in state.content.buildings]
    for pos in list(city.territory):
        pass
    state.add_log(f"{state.factions[new_faction].name} captures {city.name}!")
    state.bus.publish("CityCaptured", {"city_id": city.id, "to": new_faction,
                                       "from": old_faction.id})
    from dominion.core.victory import check_elimination
    check_elimination(state, old_faction.id)
    return city.id


def _remove_unit(state, unit: Unit, killer: Unit | None) -> None:
    state.units.pop(unit.id, None)
    if killer is not None and killer.faction_id in state.factions:
        faction = state.factions[killer.faction_id]
        faction.kills += 1
        grant_xp(killer, config.XP_KILL_BONUS)
        refresh_promotion_choices(killer)
    state.bus.publish("UnitDied", {"unit_id": unit.id,
                                   "faction": unit.faction_id})
