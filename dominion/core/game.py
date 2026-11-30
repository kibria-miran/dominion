"""GameState (pure serialisable dataclass tree) and the Game orchestrator."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from dominion import config
from dominion.core import barbarians, diplomacy, random_events, research, victory
from dominion.core import economy
from dominion.core.content import Content, load_content
from dominion.core.entities import BarbCamp, City, Faction, ProductionItem, \
    Relation, Unit, jsonable
from dominion.core.events_bus import EventBus
from dominion.core.map_gen import generate_map
from dominion.core.pathfinding import PathCache
from dominion.core.rng import GameRNG
from dominion.core.terrain import TerrainGrid
from dominion.core.vision import FactionVision, recompute_all_visions


@dataclass
class GameState:
    seed: int = 0
    turn: int = 1
    max_turns: int = config.DEFAULT_TURN_LIMIT
    map_size: str = "medium"
    map_type: str = "pangaea"
    difficulty: str = "normal"
    terrain: TerrainGrid = field(default_factory=lambda: TerrainGrid(1, 1))
    units: dict[int, Unit] = field(default_factory=dict)
    cities: dict[int, City] = field(default_factory=dict)
    factions: dict[str, Faction] = field(default_factory=dict)
    relations: dict[tuple[str, str], Relation] = field(default_factory=dict)
    visions: dict[str, FactionVision] = field(default_factory=dict)
    improvements: dict[tuple[int, int], str] = field(default_factory=dict)
    ruins: set[tuple[int, int]] = field(default_factory=set)
    barb_camps: list[BarbCamp] = field(default_factory=list)
    original_capitals: dict[str, int] = field(default_factory=dict)
    turn_order: list[str] = field(default_factory=list)
    human_faction_id: Optional[str] = None
    active_faction_id: Optional[str] = None
    game_over: bool = False
    winner: Optional[str] = None
    victory_type: Optional[str] = None
    next_unit_id: int = 1
    next_city_id: int = 1
    next_camp_id: int = 1
    command_log: list[dict] = field(default_factory=list)
    score_history: list[dict] = field(default_factory=list)
    pending_event: Optional[dict] = None
    last_event_turn: int = -100
    rng: GameRNG = field(default_factory=lambda: GameRNG(0))
    log: list[str] = field(default_factory=list)

    # runtime helpers (never serialised)
    content: Content = field(default_factory=load_content, repr=False,
                             compare=False)
    bus: EventBus = field(default_factory=EventBus, repr=False, compare=False)
    path_cache: PathCache = field(default_factory=PathCache, repr=False,
                                  compare=False)
    ai_debug: dict[str, dict] = field(default_factory=dict, repr=False,
                                      compare=False)
    vision_dirty: bool = False

    # ------------------------------------------------------------ lookups --
    def faction_units(self, faction_id: str) -> list[Unit]:
        return [u for u in self.units.values() if u.faction_id == faction_id]

    def faction_cities(self, faction_id: str) -> list[City]:
        return [c for c in self.cities.values() if c.faction_id == faction_id]

    def units_at(self, x: int, y: int) -> list[Unit]:
        return [u for u in self.units.values() if u.x == x and u.y == y]

    def city_at(self, x: int, y: int) -> Optional[City]:
        for city in self.cities.values():
            if city.x == x and city.y == y:
                return city
        return None

    def tile_owner(self, x: int, y: int) -> Optional[str]:
        for city in sorted(self.cities.values(), key=lambda c: c.id):
            if (x, y) in city.territory:
                return city.faction_id
        return None

    def get_relation(self, a: str, b: str) -> Relation:
        if a == b:
            raise ValueError("relation requires two different factions")
        key = (a, b) if a < b else (b, a)
        if key not in self.relations:
            self.relations[key] = Relation(a=key[0], b=key[1])
        return self.relations[key]

    def is_at_war(self, a: str, b: str) -> bool:
        if a == config.BARBARIAN_FACTION_ID or b == config.BARBARIAN_FACTION_ID:
            return True
        return self.get_relation(a, b).state == "war"

    def add_log(self, message: str) -> None:
        self.log.append(f"t{self.turn}: {message}")
        if len(self.log) > config.LOG_LIMIT:
            del self.log[: len(self.log) - config.LOG_LIMIT]

    def spawn_unit(self, unit_type: str, faction_id: str, x: int, y: int) -> Unit:
        spec = self.content.units[unit_type]
        spot = self._free_spawn_tile(x, y, spec)
        unit = Unit(id=self.next_unit_id, unit_type=unit_type,
                    faction_id=faction_id, x=spot[0], y=spot[1],
                    hp=int(spec["max_hp"]), max_hp=int(spec["max_hp"]),
                    mp=float(spec["move"]), max_mp=float(spec["move"]),
                    created_turn=self.turn)
        self.next_unit_id += 1
        self.units[unit.id] = unit
        return unit

    def _free_spawn_tile(self, x: int, y: int, spec: dict) -> tuple[int, int]:
        candidates = [(x, y)]
        candidates += [(nx, ny) for nx, ny in
                       self.terrain.neighbors(x, y, True)]
        for pos in candidates:
            if not self.terrain.in_bounds(*pos):
                continue
            tile = self.terrain.get(*pos)
            if not tile.passable:
                continue
            if spec["domain"] == "sea" and tile.is_land:
                continue
            if spec["domain"] != "sea" and tile.is_water:
                continue
            here = self.units_at(*pos)
            if not here:
                return pos
            if all(self.content.units[u.unit_type]["unit_class"] == "civilian"
                   for u in here) and spec["unit_class"] != "civilian":
                return pos
            if all(self.content.units[u.unit_type]["unit_class"] != "civilian"
                   for u in here) and spec["unit_class"] == "civilian":
                return pos
        return x, y

    # -------------------------------------------------------- serialising --
    def to_dict(self) -> dict:
        data = {
            "save_version": config.SAVE_VERSION,
            "seed": self.seed, "turn": self.turn, "max_turns": self.max_turns,
            "map_size": self.map_size, "map_type": self.map_type,
            "difficulty": self.difficulty,
            "terrain": self.terrain.to_dict(),
            "units": {uid: u.to_dict() for uid, u in self.units.items()},
            "cities": {cid: c.to_dict() for cid, c in self.cities.items()},
            "factions": {fid: f.to_dict() for fid, f in self.factions.items()},
            "relations": [rel.to_dict() for _, rel in
                          sorted(self.relations.items())],
            "visions": {fid: v.to_dict() for fid, v in self.visions.items()},
            "improvements": {f"{x},{y}": name for (x, y), name in
                             sorted(self.improvements.items())},
            "ruins": sorted([list(p) for p in self.ruins]),
            "barb_camps": [c.to_dict() for c in self.barb_camps],
            "original_capitals": dict(self.original_capitals),
            "turn_order": list(self.turn_order),
            "human_faction_id": self.human_faction_id,
            "active_faction_id": self.active_faction_id,
            "game_over": self.game_over, "winner": self.winner,
            "victory_type": self.victory_type,
            "next_unit_id": self.next_unit_id,
            "next_city_id": self.next_city_id,
            "next_camp_id": self.next_camp_id,
            "command_log": jsonable(self.command_log),
            "score_history": jsonable(self.score_history),
            "pending_event": jsonable(self.pending_event),
            "last_event_turn": self.last_event_turn,
            "rng": self.rng.get_state(),
        }
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "GameState":
        state = cls()
        state.seed = int(data.get("seed", 0))
        state.turn = int(data.get("turn", 1))
        state.max_turns = int(data.get("max_turns", config.DEFAULT_TURN_LIMIT))
        state.map_size = data.get("map_size", "medium")
        state.map_type = data.get("map_type", "pangaea")
        state.difficulty = data.get("difficulty", "normal")
        state.terrain = TerrainGrid.from_dict(data["terrain"])
        state.units = {int(uid): Unit.from_dict(u)
                       for uid, u in data.get("units", {}).items()}
        state.cities = {int(cid): City.from_dict(c)
                        for cid, c in data.get("cities", {}).items()}
        state.factions = {fid: Faction.from_dict(f)
                          for fid, f in data.get("factions", {}).items()}
        state.relations = {}
        for rel in data.get("relations", []):
            parsed = Relation.from_dict(rel)
            state.relations[(parsed.a, parsed.b)] = parsed
        state.visions = {fid: FactionVision.from_dict(v)
                         for fid, v in data.get("visions", {}).items()}
        state.improvements = {}
        for key, name in data.get("improvements", {}).items():
            x, y = key.split(",")
            state.improvements[(int(x), int(y))] = name
        state.ruins = {(int(p[0]), int(p[1])) for p in data.get("ruins", [])}
        state.barb_camps = [BarbCamp.from_dict(c)
                            for c in data.get("barb_camps", [])]
        state.original_capitals = {fid: int(cid) for fid, cid in
                                   data.get("original_capitals", {}).items()}
        state.turn_order = list(data.get("turn_order", []))
        state.human_faction_id = data.get("human_faction_id")
        state.active_faction_id = data.get("active_faction_id")
        state.game_over = bool(data.get("game_over", False))
        state.winner = data.get("winner")
        state.victory_type = data.get("victory_type")
        state.next_unit_id = int(data.get("next_unit_id", 1))
        state.next_city_id = int(data.get("next_city_id", 1))
        state.next_camp_id = int(data.get("next_camp_id", 1))
        state.command_log = list(data.get("command_log", []))
        state.score_history = list(data.get("score_history", []))
        state.pending_event = data.get("pending_event")
        state.last_event_turn = int(data.get("last_event_turn", -100))
        state.rng = GameRNG.from_state(data.get("rng") or GameRNG(0).get_state())
        state.bus = EventBus()
        state.path_cache = PathCache()
        state.content = load_content()
        state.ai_debug = {}
        state.vision_dirty = False
        return state

def create_game(seed: int = 42, map_size: str = "medium",
                map_type: str = "pangaea", num_ais: int = 3,
                difficulty: str = "normal",
                human_faction: Optional[str] = "aurelia",
                max_turns: int = config.DEFAULT_TURN_LIMIT,
                content: Content | None = None) -> GameState:
    """Create a fresh, fully deterministic game state."""
    if map_size not in config.MAP_SIZES:
        raise ValueError(f"unknown map size '{map_size}'")
    if map_type not in config.MAP_TYPES:
        raise ValueError(f"unknown map type '{map_type}'")
    if difficulty not in config.DIFFICULTY_SETTINGS:
        raise ValueError(f"unknown difficulty '{difficulty}'")
    content = content or load_content()

    roster = {entry["id"]: entry for entry in config.FACTION_ROSTER}
    if human_faction is not None and human_faction != "random" \
            and human_faction not in roster:
        raise ValueError(f"unknown faction '{human_faction}'")
    if human_faction == "random":
        human_faction = roster[sorted(roster)[seed % len(roster)]]["id"]

    num_civ = num_ais + (1 if human_faction else 0)
    if num_civ < 1:
        raise ValueError("at least one civilization is required")
    rng = GameRNG(seed)
    width, height = config.MAP_SIZES[map_size]
    generated = generate_map(width, height, map_type, rng, num_civ)

    chosen: list[str] = []
    if human_faction:
        chosen.append(human_faction)
    for entry in config.FACTION_ROSTER:
        if len(chosen) >= num_civ:
            break
        if entry["id"] not in chosen:
            chosen.append(entry["id"])

    state = GameState(seed=seed, turn=1, max_turns=max_turns,
                      map_size=map_size, map_type=map_type,
                      difficulty=difficulty, terrain=generated.terrain,
                      content=content, rng=rng)

    barbarian = Faction(id=config.BARBARIAN_FACTION_ID, name="Barbarians",
                        personality="aggressive", color=8,
                        border_glyph="o", is_barbarian=True)
    state.factions[barbarian.id] = barbarian

    for i, fid in enumerate(chosen):
        entry = roster[fid]
        faction = Faction(id=fid, name=entry["name"],
                          personality=entry["personality"],
                          color=entry["color"],
                          border_glyph=entry["border_glyph"],
                          city_names=list(entry["city_names"]),
                          is_human=(fid == human_faction),
                          gold=config.STARTING_GOLD)
        state.factions[fid] = faction
        start = generated.starts[i]
        city = City(id=state.next_city_id, name=entry["city_names"][0],
                    faction_id=fid, x=start[0], y=start[1],
                    is_capital=True, founded_turn=state.turn)
        city.territory = list(state.terrain.neighbors(start[0], start[1], True))
        city.territory.append(start)
        state.next_city_id += 1
        state.cities[city.id] = city
        state.original_capitals[fid] = city.id
        for unit_type in config.STARTING_UNITS:
            state.spawn_unit(unit_type, fid, start[0], start[1])
        state.visions[fid] = FactionVision(faction_id=fid)

    state.visions[config.BARBARIAN_FACTION_ID] = FactionVision(
        faction_id=config.BARBARIAN_FACTION_ID)
    state.turn_order = [fid for fid in chosen
                        if state.factions[fid].is_human] + \
        [fid for fid in chosen if not state.factions[fid].is_human]
    state.human_faction_id = human_faction
    state.active_faction_id = human_faction or state.turn_order[0]
    recompute_all_visions(state)
    state.add_log(f"{GAME_START_LINE} (seed {seed}, {map_size} {map_type}, "
                  f"difficulty {difficulty})")
    return state


GAME_START_LINE = "A new age dawns"


class Game:
    """Turn orchestration: executes rounds, autosaves, and validates commands."""

    def __init__(self, state: GameState, autosave: bool = True,
                 settings: dict | None = None) -> None:
        self.state = state
        self.autosave = autosave
        self.settings = settings or {}

    # ------------------------------------------------------------ commands --
    def execute(self, command) -> dict:
        if self.state.game_over:
            from dominion.core.commands import CommandError
            raise CommandError("the game is over")
        from dominion.core.commands import execute_command
        return execute_command(self.state, command)

    # ---------------------------------------------------------------- turns --
    def run_round(self) -> None:
        state = self.state
        if state.game_over:
            return
        from dominion.core.commands import BeginFactionTurn, EndFactionTurn, \
            execute_command

        for fid in list(state.turn_order):
            faction = state.factions.get(fid)
            if faction is None or not faction.alive:
                continue
            if fid == state.human_faction_id:
                continue
            execute_command(state, BeginFactionTurn(faction_id=fid))
            from dominion.ai.planner import AIController
            AIController(state).take_turn(fid)
            if state.game_over:
                break
            execute_command(state, EndFactionTurn(faction_id=fid))

        if not state.game_over:
            self._world_turn()
        state.turn += 1
        self._record_score()
        state.active_faction_id = state.human_faction_id or \
            (state.turn_order[0] if state.turn_order else None)
        human = state.factions.get(state.human_faction_id) \
            if state.human_faction_id else None
        if human is not None and human.alive and not state.game_over:
            execute_command(state, BeginFactionTurn(faction_id=human.id))
        self._autosave()

    def end_turn(self) -> None:
        self.run_round()

    def _world_turn(self) -> None:
        state = self.state
        barbarians.barbarian_turn(state)
        barbarians.respawn_check(state)
        diplomacy.update_border_tension(state)
        diplomacy.decay_relations(state)
        for faction in list(state.factions.values()):
            if not faction.alive or faction.is_barbarian:
                continue
            random_events.maybe_trigger_event(state, faction)
            if faction.current_tech is None and not faction.is_human:
                available = research.available_techs(state, faction)
                if available:
                    faction.current_tech = available[0]
        victory.check_victory(state)

    def _record_score(self) -> None:
        from dominion.core.score import scoreboard
        state = self.state
        if state.turn % 10 == 0 or state.game_over:
            state.score_history.append({"turn": state.turn,
                                        "scores": {r["faction"]: r["score"]
                                                   for r in scoreboard(state)}})

    def _autosave(self) -> None:
        if not self.autosave or self.state.game_over:
            return
        interval = int((self.settings or {}).get("autosave_interval",
                                                 config.AUTOSAVE_INTERVAL))
        if interval <= 0 or self.state.turn % interval != 0:
            return
        from dominion.core.save import autosave_path, save_game
        try:
            save_game(self.state, autosave_path("autosave"))
        except OSError:
            pass
