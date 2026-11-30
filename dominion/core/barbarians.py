"""Barbarian camps, raiders, raiding, and camp clearing."""

from __future__ import annotations

from dominion import config
from dominion.core.entities import BarbCamp, Unit


def _era_index(state) -> int:
    eras = []
    for faction in state.factions.values():
        if faction.is_barbarian or not faction.alive:
            continue
        for tech_id in faction.techs:
            eras.append(int(state.content.techs[tech_id]["era"]))
    return max(eras) if eras else 1


def _raider_type_for_era(state, era: int) -> str:
    if era >= config.BARB_UNIT_UPGRADE_ERAS[1]:
        return "musketman"
    if era >= config.BARB_UNIT_UPGRADE_ERAS[0]:
        return "swordsman"
    return "barbarian_raider"


def camp_capacity(state) -> int:
    land_tiles = sum(1 for x, y in state.terrain.all_positions()
                     if state.terrain.get(x, y).is_land
                     and state.terrain.get(x, y).passable
                     and state.tile_owner(x, y) is None)
    return land_tiles // config.BARB_TILES_PER_CAMP


def spawn_camps(state) -> int:
    """Top up barbarian camps to the density cap.  Returns camps created."""
    created = 0
    capacity = camp_capacity(state)
    existing = {(c.x, c.y) for c in state.barb_camps}
    while len(state.barb_camps) < capacity:
        candidates = [(x, y) for x, y in state.terrain.all_positions()
                      if state.terrain.get(x, y).is_land
                      and state.terrain.get(x, y).passable
                      and state.terrain.get(x, y).terrain != "mountains"
                      and (x, y) not in existing
                      and state.tile_owner(x, y) is None
                      and not state.units_at(x, y)]
        if not candidates:
            break
        pos = state.rng.choice(candidates)
        camp = BarbCamp(id=state.next_camp_id, x=pos[0], y=pos[1],
                        founded_turn=state.turn)
        state.next_camp_id += 1
        state.barb_camps.append(camp)
        existing.add(pos)
        _spawn_raiders(state, camp)
        created += 1
    return created


def _spawn_raiders(state, camp: BarbCamp) -> None:
    if len(state.faction_units(config.BARBARIAN_FACTION_ID)) >= \
            config.BARB_GLOBAL_UNIT_CAP:
        return
    era = _era_index(state)
    unit_type = _raider_type_for_era(state, era)
    spec = state.content.units[unit_type]
    count = min(config.BARB_MAX_PER_CAMP, 1 + era // 6)
    for _ in range(count):
        spot = _free_adjacent(state, camp.x, camp.y)
        if spot is None:
            break
        unit = state.spawn_unit(unit_type, config.BARBARIAN_FACTION_ID,
                                spot[0], spot[1])
        unit.hp = spec["max_hp"]


def _free_adjacent(state, x: int, y: int):
    options = []
    for nx, ny in state.terrain.neighbors(x, y, True):
        tile = state.terrain.get(nx, ny)
        if tile.is_land and tile.passable and tile.terrain != "mountains" \
                and not state.units_at(nx, ny):
            options.append((nx, ny))
    return state.rng.choice(options) if options else None


def respawn_check(state) -> int:
    if state.turn % config.BARB_SPAWN_INTERVAL == 0:
        return spawn_camps(state)
    return 0


def clear_camp_reward(state, faction_id: str, camp: BarbCamp) -> int:
    reward = config.BARB_CLEAR_REWARD_GOLD * camp.camp_level
    state.factions[faction_id].gold += reward
    state.barb_camps = [c for c in state.barb_camps if c.id != camp.id]
    state.add_log(f"{state.factions[faction_id].name} clears a barbarian camp "
                  f"(+{reward} gold).")
    return reward


def barbarian_turn(state) -> None:
    """Raiders move toward nearby targets and attack; camps spawn raiders."""
    barbarians = state.factions.get(config.BARBARIAN_FACTION_ID)
    if barbarians is None or not barbarians.alive:
        return
    camps = list(state.barb_camps)
    for camp in camps:
        units_here = [u for u in state.units_at(camp.x, camp.y)
                      if u.faction_id == config.BARBARIAN_FACTION_ID]
        if len(units_here) < config.BARB_MAX_PER_CAMP and \
                (state.turn - camp.founded_turn) % config.BARB_SPAWN_INTERVAL == 0:
            _spawn_raiders(state, camp)

    from dominion.core import combat
    from dominion.core.commands import Attack, execute_command

    for unit in state.faction_units(config.BARBARIAN_FACTION_ID):
        if state.game_over:
            break
        if unit.hp <= 0:
            continue
        unit.mp = unit.max_mp
        target = _nearest_target(state, unit)
        if target is None:
            continue
        tx, ty = target
        if max(abs(unit.x - tx), abs(unit.y - ty)) == 1:
            from dominion.core.commands import Attack as A
            try:
                execute_command(state, A(faction_id=unit.faction_id,
                                         attacker_id=unit.id,
                                         target_x=tx, target_y=ty))
            except Exception:
                continue
            continue
        _step_toward(state, unit, tx, ty)


def _nearest_target(state, unit: Unit):
    best = None
    best_dist = 10 ** 9
    for other in state.units.values():
        if other.faction_id == config.BARBARIAN_FACTION_ID:
            continue
        d = abs(other.x - unit.x) + abs(other.y - unit.y)
        if d < best_dist:
            best_dist, best = d, (other.x, other.y)
    return best


def _step_toward(state, unit: Unit, tx: int, ty: int) -> None:
    from dominion.core import pathfinding
    from dominion.core.commands import MoveUnit, execute_command

    options = pathfinding.reachable_tiles(state, unit)
    if not options:
        return
    best = min(options, key=lambda pos: (max(abs(pos[0] - tx), abs(pos[1] - ty)),
                                         options[pos], pos))
    if max(abs(best[0] - tx), abs(best[1] - ty)) < \
            max(abs(unit.x - tx), abs(unit.y - ty)):
        try:
            execute_command(state, MoveUnit(faction_id=unit.faction_id,
                                            unit_id=unit.id,
                                            x=best[0], y=best[1]))
        except Exception:
            pass


def check_camp_clearing(state, unit) -> None:
    """Called when a non-barbarian unit ends on a camp tile."""
    if unit.faction_id == config.BARBARIAN_FACTION_ID:
        return
    for camp in list(state.barb_camps):
        if camp.x == unit.x and camp.y == unit.y:
            if not any(u.faction_id == config.BARBARIAN_FACTION_ID
                       for u in state.units_at(unit.x, unit.y)):
                clear_camp_reward(state, unit.faction_id, camp)
