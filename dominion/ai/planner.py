"""Utility planner: goal scoring and command issuance.

The planner reads ONLY its own faction state, explored terrain, and the
BeliefMap - never hidden enemy data (see ai/beliefs.py and the no-cheat test).
"""

from __future__ import annotations

from dominion import config
from dominion.ai.beliefs import BeliefMap
from dominion.ai.debug import record_threat_map
from dominion.ai.personalities import weights_for
from dominion.ai.roles import assign_roles


class AIController:
    def __init__(self, state) -> None:
        self.state = state

    # ------------------------------------------------------------- plumbing --
    def _run(self, command) -> dict | None:
        """Issue a command; rejected commands are ignored safely."""
        from dominion.core.commands import CommandError, execute_command
        try:
            return execute_command(self.state, command)
        except CommandError:
            return None

    def take_turn(self, faction_id: str) -> None:
        state = self.state
        faction = state.factions.get(faction_id)
        if faction is None or not faction.alive or state.game_over:
            return
        beliefs = BeliefMap.from_state(state, faction_id)
        roles = assign_roles(state, faction_id, beliefs)
        weights = weights_for(faction.personality)
        goals = self._score_goals(faction, beliefs, weights)

        state.ai_debug[faction_id] = {
            "goals": [g["goal"] for g in goals[:3]],
            "roles": {str(uid): role for uid, role in roles.items()},
            "threat_map": record_threat_map({}, beliefs),
            "turn": state.turn,
        }

        self._manage_research(faction, goals)
        self._manage_cities(faction, beliefs, weights)
        self._order_units(faction, beliefs, roles, weights)
        self._maybe_diplomacy(faction, beliefs)

    # -------------------------------------------------------------- goals ----
    def _score_goals(self, faction, beliefs, weights) -> list[dict]:
        state = self.state
        cities = state.faction_cities(faction.id)
        goals: list[dict] = []

        need_expand = max(0, config.DIFFICULTY_SETTINGS.get(
            state.difficulty, {}).get("settler_target",
                                      config.AI_SETTLER_TARGET_CITIES)
            - len(cities))
        goals.append({"goal": "expand",
                      "score": weights.expand * (need_expand * 2
                                                 - (len(state.faction_units(faction.id)) and 0))})

        threat = len(beliefs.enemy_units) + len(beliefs.enemy_cities)
        goals.append({"goal": "defend",
                      "score": weights.defend * (1 + threat * 0.5)})
        if beliefs.enemy_cities and weights.attack > 0:
            goals.append({"goal": "attack",
                          "score": weights.attack * (2 + len(beliefs.enemy_units))})
        goals.append({"goal": "tech",
                      "score": weights.tech * (1 + len(cities) * 0.5)})
        goals.append({"goal": "trade", "score": weights.trade})
        goals.append({"goal": "wonder",
                      "score": weights.wonder * (1 if len(cities) >= 3 else 0)})
        return sorted(goals, key=lambda g: (-g["score"], g["goal"]))

    # ----------------------------------------------------------- research ----
    def _manage_research(self, faction, goals) -> None:
        from dominion.core.commands import SetResearch
        from dominion.core.research import available_techs
        if faction.current_tech is not None:
            return
        available = available_techs(self.state, faction)
        if not available:
            return
        wants_tech = any(g["goal"] == "tech" and g["score"] > 0
                         for g in goals)
        if wants_tech or True:
            self._run(SetResearch(faction_id=faction.id, tech_id=available[0]))

    # -------------------------------------------------------------- cities ----
    def _manage_cities(self, faction, beliefs, weights) -> None:
        from dominion.core.commands import SetProduction
        from dominion.core.economy import can_produce
        state = self.state
        for city in state.faction_cities(faction.id):
            if city.queue:
                continue
            order = self._production_priority(faction, city, beliefs, weights)
            for kind, item_id in order:
                ok, _ = can_produce(state, faction, kind, item_id, city=city)
                if ok:
                    self._run(SetProduction(faction_id=faction.id,
                                            city_id=city.id, kind=kind,
                                            item_id=item_id, replace=True))
                    break

    def _production_priority(self, faction, city, beliefs, weights) -> list[tuple]:
        state = self.state
        units = state.faction_units(faction.id)
        cities = state.faction_cities(faction.id)
        settlers = sum(1 for u in units if u.unit_type == "settler")
        workers = sum(1 for u in units if u.unit_type == "worker")
        explorers = sum(1 for u in units if u.unit_type == "explorer")
        target_cities = config.DIFFICULTY_SETTINGS.get(state.difficulty, {}) \
            .get("settler_target", config.AI_SETTLER_TARGET_CITIES)

        order: list[tuple] = []
        from dominion.core.research import available_techs
        if not available_techs(state, faction):
            wonder = self._best_wonder(faction)
            if wonder is not None:
                order.append(("wonder", wonder))
        if settlers < 1 and len(cities) < target_cities:
            order.append(("unit", "settler"))
        if workers < 1 + len(cities) // 2:
            order.append(("unit", "worker"))
        if explorers < 2:
            order.append(("unit", "explorer"))
        if cities and city is cities[0] and weights.wonder > 0:
            wonder = self._best_wonder(faction)
            if wonder is not None:
                order.append(("wonder", wonder))
        order.append(("unit", self._best_military(faction)))
        order.append(("building", self._best_building(faction, city)))
        order.append(("unit", "warrior"))
        return order

    def _best_wonder(self, faction) -> str | None:
        state = self.state
        best, best_cost = None, 10 ** 9
        for wid, spec in state.content.wonders.items():
            tech = spec.get("tech")
            if tech and tech not in faction.techs:
                continue
            cost = int(spec.get("cost", 0))
            if cost < best_cost:
                best, best_cost = wid, cost
        return best

    def _best_military(self, faction) -> str:
        state = self.state
        best, best_power = "warrior", -1
        for uid, spec in state.content.units.items():
            tech = spec.get("tech")
            if tech and tech not in faction.techs:
                continue
            if spec["unit_class"] in ("civilian", "naval"):
                continue
            if spec.get("resource"):
                continue
            power = spec["attack"] + spec["defense"]
            if power > best_power:
                best, best_power = uid, power
        return best

    def _best_building(self, faction, city) -> str | None:
        state = self.state
        for bid, spec in sorted(state.content.buildings.items()):
            tech = spec.get("tech")
            if tech and tech not in faction.techs:
                continue
            if bid in city.buildings:
                continue
            return bid
        return "monument"

    # --------------------------------------------------------------- units ----
    def _order_units(self, faction, beliefs, roles, weights) -> None:
        from dominion.core.commands import Attack, Fortify, FoundCity, MoveUnit
        state = self.state
        depth = config.DIFFICULTY_SETTINGS.get(state.difficulty, {}) \
            .get("planning_depth", 1)

        targets = self._candidate_targets(faction, beliefs)

        for unit in state.faction_units(faction.id):
            if unit.id not in state.units:
                continue
            role = roles.get(unit.id)
            if role == "retreat":
                self._run(Fortify(faction_id=faction.id, unit_id=unit.id))
                continue
            if role == "worker":
                if not unit.worker_task:
                    self._try_improve(unit)
                continue
            if role == "settler":
                site = self._settle_site(unit)
                if site is not None:
                    self._step_or_found(unit, site, FoundCity)
                    continue
                self._step_toward(unit, self._explore_target(unit, beliefs))
                continue
            if role == "explorer":
                self._step_toward(unit, self._explore_target(unit, beliefs))
                continue
            if role == "defender":
                home = self._nearest_own_city(unit, faction.id)
                if home is not None and max(abs(unit.x - home[0]),
                                            abs(unit.y - home[1])) > 1:
                    self._step_toward(unit, home)
                else:
                    self._run(Fortify(faction_id=faction.id, unit_id=unit.id))
                continue
            if role == "strike_force":
                if self._attack_adjacent(unit):
                    continue
                strike_target = targets[0] if targets else None
                if strike_target is not None and \
                        (depth > 1 or self._force_ready(faction)):
                    self._step_toward(unit, strike_target)
                elif not self._force_ready(faction):
                    self._run(Fortify(faction_id=faction.id, unit_id=unit.id))
                continue
            if self._attack_adjacent(unit):
                continue
            self._step_toward(unit, self._explore_target(unit, beliefs))

    def _force_ready(self, faction) -> bool:
        military = [u for u in self.state.faction_units(faction.id)
                    if self.state.content.units[u.unit_type]["unit_class"]
                    not in ("civilian",)]
        return len(military) >= config.AI_STRIKE_MIN_FORCE

    def _candidate_targets(self, faction, beliefs) -> list[tuple[int, int]]:
        """Top-3 nearest believed enemy cities + top-2 weakest, path-cached."""
        state = self.state
        own = state.faction_cities(faction.id)
        if not own or not beliefs.enemy_cities:
            return []
        origin = own[0]
        scored = []
        for sighting in beliefs.enemy_cities.values():
            distance = max(abs(sighting.x - origin.x),
                           abs(sighting.y - origin.y))
            scored.append((distance, sighting.x, sighting.y))
        scored.sort()
        nearest = [(x, y) for _d, x, y in scored[:3]]
        weakest = sorted(scored, key=lambda t: (t[0], -t[1]))[:2]
        for _d, x, y in weakest:
            if (x, y) not in nearest:
                nearest.append((x, y))
        return nearest

    def _attack_adjacent(self, unit) -> bool:
        from dominion.core.commands import Attack
        state = self.state
        for nx, ny in state.terrain.neighbors(unit.x, unit.y, True):
            target_city = state.city_at(nx, ny)
            if target_city is not None and \
                    target_city.faction_id == unit.faction_id:
                continue
            enemies = [u for u in state.units_at(nx, ny)
                       if u.faction_id != unit.faction_id]
            if enemies or (target_city is not None and
                           state.is_at_war(unit.faction_id,
                                           target_city.faction_id)):
                result = self._run(Attack(faction_id=unit.faction_id,
                                          attacker_id=unit.id,
                                          target_x=nx, target_y=ny))
                if result is not None:
                    return True
        return False

    def _step_or_found(self, unit, site, found_cls) -> None:
        from dominion.core.commands import FoundCity
        if (unit.x, unit.y) == site:
            self._run(FoundCity(faction_id=unit.faction_id, unit_id=unit.id))
            return
        self._step_toward(unit, site)

    def _settle_site(self, unit):
        state = self.state
        best, best_score = None, -1.0
        for dy in range(-5, 6):
            for dx in range(-5, 6):
                x, y = unit.x + dx, unit.y + dy
                if not state.terrain.in_bounds(x, y):
                    continue
                tile = state.terrain.get(x, y)
                if not tile.is_land or not tile.passable \
                        or tile.terrain == "mountains":
                    continue
                if max(abs(x - unit.x), abs(y - unit.y)) < config.MIN_CITY_DISTANCE \
                        and (x, y) != (unit.x, unit.y):
                    continue
                ok = True
                for city in state.cities.values():
                    if max(abs(city.x - x), abs(city.y - y)) < \
                            config.MIN_CITY_DISTANCE:
                        ok = False
                        break
                if not ok:
                    continue
                if any(state.tile_owner(nx, ny) not in (None, unit.faction_id)
                       for nx, ny in state.terrain.neighbors(x, y, True)):
                    continue
                food = tile.yields()[0] + sum(
                    state.terrain.get(*p).yields()[0]
                    for p in state.terrain.neighbors(x, y, True))
                if food > best_score:
                    best, best_score = (x, y), food
        return best

    def _try_improve(self, unit) -> None:
        from dominion.core.commands import ImproveTile
        state = self.state
        faction = state.factions[unit.faction_id]
        tile = state.terrain.get(unit.x, unit.y)
        if state.improvements.get((unit.x, unit.y)):
            return
        for imp_id, imp in config.IMPROVEMENTS.items():
            if imp_id == "road":
                continue
            tech = imp.get("tech")
            if tech and tech not in faction.techs:
                continue
            allowed = imp.get("terrains")
            if allowed and tile.terrain not in allowed:
                continue
            resource = imp.get("resource")
            if resource is not None and tile.resource != resource:
                continue
            self._run(ImproveTile(faction_id=unit.faction_id, unit_id=unit.id,
                                  improvement=imp_id))
            return

    def _explore_target(self, unit, beliefs) -> tuple[int, int] | None:
        state = self.state
        best, best_score = None, -1.0
        for dy in range(-8, 9):
            for dx in range(-8, 9):
                x, y = unit.x + dx, unit.y + dy
                if not state.terrain.in_bounds(x, y):
                    continue
                if (x, y) in beliefs.explored:
                    continue
                score = -(abs(dx) + abs(dy))
                if score > best_score:
                    best, best_score = (x, y), score
        if best is None and beliefs.enemy_cities:
            sighting = next(iter(beliefs.enemy_cities.values()))
            best = (sighting.x, sighting.y)
        return best

    def _nearest_own_city(self, unit, faction_id: str):
        cities = self.state.faction_cities(faction_id)
        if not cities:
            return None
        return min(((c.x, c.y) for c in cities),
                   key=lambda pos: (max(abs(pos[0] - unit.x),
                                        abs(pos[1] - unit.y)), pos))

    def _step_toward(self, unit, target) -> None:
        from dominion.core.commands import MoveUnit
        state = self.state
        if target is None:
            return
        options = self._reachable(state, unit)
        if not options:
            return
        best = min(options, key=lambda pos: (max(abs(pos[0] - target[0]),
                                                 abs(pos[1] - target[1])),
                                             options[pos], pos))
        if max(abs(best[0] - target[0]), abs(best[1] - target[1])) < \
                max(abs(unit.x - target[0]), abs(unit.y - target[1])):
            self._run(MoveUnit(faction_id=unit.faction_id, unit_id=unit.id,
                               x=best[0], y=best[1]))

    def _reachable(self, state, unit) -> dict:
        from dominion.core import pathfinding
        return pathfinding.reachable_tiles(state, unit)

    # ----------------------------------------------------------- diplomacy ----
    def _maybe_diplomacy(self, faction, beliefs) -> None:
        from dominion.core.commands import DeclareWar, ProposePeace
        state = self.state
        for rel in list(state.relations.values()):
            other = rel.b if rel.a == faction.id else \
                (rel.a if rel.b == faction.id else None)
            if other is None or other == config.BARBARIAN_FACTION_ID:
                continue
            target = state.factions.get(other)
            if target is None or not target.alive:
                continue
            if rel.met and rel.state == "war" and rel.war_turns > 12:
                self._run(ProposePeace(faction_id=faction.id, target=other))
            elif rel.met and rel.state == "peace" and rel.score < \
                    config.RELATION_WAR_THRESHOLD and \
                    weights_for(faction.personality).attack > 1.0:
                self._run(DeclareWar(faction_id=faction.id, target=other))
