"""Pure-data entity classes: Unit, City, Faction, ProductionItem, Relation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from dominion import config


@dataclass
class ProductionItem:
    kind: str = "unit"          # unit | building | wonder
    item_id: str = ""
    progress: float = 0.0
    cost: float = 0.0

    def to_dict(self) -> dict:
        return {"kind": self.kind, "item_id": self.item_id,
                "progress": self.progress, "cost": self.cost}

    @classmethod
    def from_dict(cls, data: dict) -> "ProductionItem":
        return cls(kind=data.get("kind", "unit"), item_id=data.get("item_id", ""),
                   progress=float(data.get("progress", 0.0)),
                   cost=float(data.get("cost", 0.0)))


@dataclass
class Unit:
    id: int
    unit_type: str
    faction_id: str
    x: int
    y: int
    hp: int
    max_hp: int
    mp: float
    max_mp: float
    level: int = 0
    xp: int = 0
    promotions: list[str] = field(default_factory=list)
    promotion_choices: list[str] = field(default_factory=list)
    fortified_turns: int = 0
    sentry: bool = False
    embarked: bool = False
    ranged_attacked_this_turn: bool = False
    goto_target: Optional[tuple[int, int]] = None
    worker_task: Optional[str] = None
    worker_turns_left: int = 0
    created_turn: int = 0
    ai_role: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "id": self.id, "unit_type": self.unit_type, "faction_id": self.faction_id,
            "x": self.x, "y": self.y, "hp": self.hp, "max_hp": self.max_hp,
            "mp": self.mp, "max_mp": self.max_mp, "level": self.level, "xp": self.xp,
            "promotions": list(self.promotions),
            "promotion_choices": list(self.promotion_choices),
            "fortified_turns": self.fortified_turns, "sentry": self.sentry,
            "embarked": self.embarked,
            "ranged_attacked_this_turn": self.ranged_attacked_this_turn,
            "goto_target": list(self.goto_target) if self.goto_target else None,
            "worker_task": self.worker_task, "worker_turns_left": self.worker_turns_left,
            "created_turn": self.created_turn, "ai_role": self.ai_role,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Unit":
        goto = data.get("goto_target")
        return cls(
            id=int(data["id"]), unit_type=data["unit_type"],
            faction_id=data["faction_id"], x=int(data["x"]), y=int(data["y"]),
            hp=int(data["hp"]), max_hp=int(data["max_hp"]),
            mp=float(data.get("mp", 0.0)), max_mp=float(data.get("max_mp", 0.0)),
            level=int(data.get("level", 0)), xp=int(data.get("xp", 0)),
            promotions=list(data.get("promotions", [])),
            promotion_choices=list(data.get("promotion_choices", [])),
            fortified_turns=int(data.get("fortified_turns", 0)),
            sentry=bool(data.get("sentry", False)),
            embarked=bool(data.get("embarked", False)),
            ranged_attacked_this_turn=bool(data.get("ranged_attacked_this_turn", False)),
            goto_target=(int(goto[0]), int(goto[1])) if goto else None,
            worker_task=data.get("worker_task"),
            worker_turns_left=int(data.get("worker_turns_left", 0)),
            created_turn=int(data.get("created_turn", 0)),
            ai_role=data.get("ai_role"),
        )


@dataclass
class City:
    id: int
    name: str
    faction_id: str
    x: int
    y: int
    pop: int = 1
    hp: int = config.CITY_MAX_HP
    max_hp: int = config.CITY_MAX_HP
    is_capital: bool = False
    territory: list[tuple[int, int]] = field(default_factory=list)
    buildings: list[str] = field(default_factory=list)
    wonders: list[str] = field(default_factory=list)
    queue: list[ProductionItem] = field(default_factory=list)
    production_overflow: float = 0.0
    manual_tiles: list[tuple[int, int]] = field(default_factory=list)
    rush_buys_this_turn: int = 0
    attacked_this_turn: bool = False
    happiness: float = 0.0
    founded_turn: int = 0
    food_bucket: float = 0.0

    def to_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name, "faction_id": self.faction_id,
            "x": self.x, "y": self.y, "pop": self.pop, "hp": self.hp,
            "max_hp": self.max_hp, "is_capital": self.is_capital,
            "territory": [[x, y] for x, y in self.territory],
            "buildings": list(self.buildings), "wonders": list(self.wonders),
            "queue": [q.to_dict() for q in self.queue],
            "production_overflow": self.production_overflow,
            "manual_tiles": [[x, y] for x, y in self.manual_tiles],
            "rush_buys_this_turn": self.rush_buys_this_turn,
            "attacked_this_turn": self.attacked_this_turn,
            "happiness": self.happiness, "founded_turn": self.founded_turn,
            "food_bucket": self.food_bucket,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "City":
        return cls(
            id=int(data["id"]), name=data.get("name", ""),
            faction_id=data["faction_id"], x=int(data["x"]), y=int(data["y"]),
            pop=int(data.get("pop", 1)), hp=int(data.get("hp", config.CITY_MAX_HP)),
            max_hp=int(data.get("max_hp", config.CITY_MAX_HP)),
            is_capital=bool(data.get("is_capital", False)),
            territory=[(int(p[0]), int(p[1])) for p in data.get("territory", [])],
            buildings=list(data.get("buildings", [])),
            wonders=list(data.get("wonders", [])),
            queue=[ProductionItem.from_dict(q) for q in data.get("queue", [])],
            production_overflow=float(data.get("production_overflow", 0.0)),
            manual_tiles=[(int(p[0]), int(p[1])) for p in data.get("manual_tiles", [])],
            rush_buys_this_turn=int(data.get("rush_buys_this_turn", 0)),
            attacked_this_turn=bool(data.get("attacked_this_turn", False)),
            happiness=float(data.get("happiness", 0.0)),
            founded_turn=int(data.get("founded_turn", 0)),
            food_bucket=float(data.get("food_bucket", 0.0)),
        )


@dataclass
class Faction:
    id: str
    name: str
    personality: str = "expansionist"
    color: int = 1
    border_glyph: str = "*"
    city_names: list[str] = field(default_factory=list)
    is_human: bool = False
    is_barbarian: bool = False
    alive: bool = True
    gold: float = 0.0
    techs: list[str] = field(default_factory=list)
    current_tech: Optional[str] = None
    science_stored: float = 0.0
    war_weariness: dict[str, float] = field(default_factory=dict)
    kills: int = 0
    science_project_done: bool = False
    city_name_idx: int = 0
    culture_total: float = 0.0
    culture_per_turn: float = 0.0

    def to_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name, "personality": self.personality,
            "color": self.color, "border_glyph": self.border_glyph,
            "city_names": list(self.city_names), "is_human": self.is_human,
            "is_barbarian": self.is_barbarian, "alive": self.alive,
            "gold": self.gold, "techs": list(self.techs),
            "current_tech": self.current_tech,
            "science_stored": self.science_stored,
            "war_weariness": dict(self.war_weariness), "kills": self.kills,
            "science_project_done": self.science_project_done,
            "city_name_idx": self.city_name_idx,
            "culture_total": self.culture_total,
            "culture_per_turn": self.culture_per_turn,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Faction":
        return cls(
            id=data["id"], name=data.get("name", data["id"]),
            personality=data.get("personality", "expansionist"),
            color=int(data.get("color", 1)),
            border_glyph=data.get("border_glyph", "*"),
            city_names=list(data.get("city_names", [])),
            is_human=bool(data.get("is_human", False)),
            is_barbarian=bool(data.get("is_barbarian", False)),
            alive=bool(data.get("alive", True)),
            gold=float(data.get("gold", 0.0)),
            techs=list(data.get("techs", [])),
            current_tech=data.get("current_tech"),
            science_stored=float(data.get("science_stored", 0.0)),
            war_weariness={k: float(v) for k, v in data.get("war_weariness", {}).items()},
            kills=int(data.get("kills", 0)),
            science_project_done=bool(data.get("science_project_done", False)),
            city_name_idx=int(data.get("city_name_idx", 0)),
            culture_total=float(data.get("culture_total", 0.0)),
            culture_per_turn=float(data.get("culture_per_turn", 0.0)),
        )


@dataclass
class Relation:
    a: str
    b: str
    met: bool = False
    state: str = "unknown"          # unknown | peace | war | alliance
    score: int = 0
    last_reason: str = ""
    open_borders: bool = False
    war_turns: int = 0
    peace_cooldown: int = 0
    techs_traded: dict[str, int] = field(default_factory=dict)

    def adjust(self, amount: int, reason: str) -> None:
        self.score = max(config.RELATION_MIN,
                         min(config.RELATION_MAX, self.score + amount))
        self.last_reason = reason

    def to_dict(self) -> dict:
        return {"a": self.a, "b": self.b, "met": self.met, "state": self.state,
                "score": self.score, "last_reason": self.last_reason,
                "open_borders": self.open_borders, "war_turns": self.war_turns,
                "peace_cooldown": self.peace_cooldown,
                "techs_traded": dict(self.techs_traded)}

    @classmethod
    def from_dict(cls, data: dict) -> "Relation":
        return cls(a=data["a"], b=data["b"], met=bool(data.get("met", False)),
                   state=data.get("state", "unknown"),
                   score=int(data.get("score", 0)),
                   last_reason=data.get("last_reason", ""),
                   open_borders=bool(data.get("open_borders", False)),
                   war_turns=int(data.get("war_turns", 0)),
                   peace_cooldown=int(data.get("peace_cooldown", 0)),
                   techs_traded={k: int(v) for k, v in data.get("techs_traded", {}).items()})


@dataclass
class BarbCamp:
    id: int
    x: int
    y: int
    founded_turn: int = 0
    camp_level: int = 1

    def to_dict(self) -> dict:
        return {"id": self.id, "x": self.x, "y": self.y,
                "founded_turn": self.founded_turn, "camp_level": self.camp_level}

    @classmethod
    def from_dict(cls, data: dict) -> "BarbCamp":
        return cls(id=int(data["id"]), x=int(data["x"]), y=int(data["y"]),
                   founded_turn=int(data.get("founded_turn", 0)),
                   camp_level=int(data.get("camp_level", 1)))


def jsonable(value: Any) -> Any:
    """Coerce tuples to lists so serialized state stays pure JSON."""
    if isinstance(value, tuple):
        return [jsonable(v) for v in value]
    if isinstance(value, list):
        return [jsonable(v) for v in value]
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    return value
