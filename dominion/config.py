"""Every balance constant and formula in Dominion lives here.

Content costs and effects belong in ``dominion/data/*.json``; numeric tuning
and formulas belong in this file.  Keep magic numbers out of core modules.
"""

from __future__ import annotations

import os
from pathlib import Path

VERSION = "1.0.0"
GAME_NAME = "DOMINION"

SAVE_VERSION = 2
DEFAULT_TURN_LIMIT = 300
COMMAND_LOG_LIMIT = 20_000
LOG_LIMIT = 200
AUTOSAVE_INTERVAL = 10

MIN_TERM_COLS = 100
MIN_TERM_ROWS = 30

# ---------------------------------------------------------------- map ----

MAP_SIZES: dict[str, tuple[int, int]] = {
    "tiny": (44, 24),
    "small": (60, 30),
    "medium": (90, 45),
    "large": (120, 60),
}
MAP_TYPES = ("pangaea", "continents", "islands")
MIN_START_DISTANCE = 6

TERRAINS: dict[str, dict] = {
    #              glyph  cost  defense vision land  food prod gold
    "deep_ocean": {"glyph": "~", "move_cost": 1.0, "defense": 0.0,
                   "vision": 0, "land": False, "yields": (1, 0, 1)},
    "shallow":    {"glyph": ",", "move_cost": 1.0, "defense": 0.0,
                   "vision": 0, "land": False, "yields": (1, 0, 1)},
    "plains":     {"glyph": ".", "move_cost": 1.0, "defense": 0.0,
                   "vision": 0, "land": True, "yields": (1, 1, 0)},
    "grassland":  {"glyph": '"', "move_cost": 1.0, "defense": 0.0,
                   "vision": 0, "land": True, "yields": (2, 0, 0)},
    "forest":     {"glyph": "T", "move_cost": 2.0, "defense": 0.25,
                   "vision": -1, "land": True, "yields": (1, 1, 0)},
    "hills":      {"glyph": "n", "move_cost": 2.0, "defense": 0.25,
                   "vision": 1, "land": True, "yields": (0, 2, 0)},
    "mountains":  {"glyph": "^", "move_cost": 99.0, "defense": 1.0,
                   "vision": 1, "land": True, "yields": (0, 0, 0)},
    "desert":     {"glyph": ":", "move_cost": 1.0, "defense": 0.0,
                   "vision": 0, "land": True, "yields": (0, 0, 1)},
    "swamp":      {"glyph": "%", "move_cost": 2.0, "defense": 0.10,
                   "vision": -1, "land": True, "yields": (1, 0, 0)},
    "tundra":     {"glyph": "_", "move_cost": 1.0, "defense": 0.0,
                   "vision": 0, "land": True, "yields": (1, 0, 0)},
}
IMPASSABLE_TERRAINS = ("mountains",)
WATER_TERRAINS = ("deep_ocean", "shallow")
COAST_TERRAIN = "shallow"

RESOURCES = ("iron", "horses", "gems", "oil", "fertile", "fish")
RESOURCE_YIELDS = {
    "iron": (0, 2, 0),
    "horses": (1, 1, 0),
    "gems": (0, 0, 3),
    "oil": (0, 2, 1),
    "fertile": (2, 0, 0),
    "fish": (2, 0, 1),
}
RESOURCE_DOMAIN = {"fish": "sea"}
RUINS_RESOURCE = "ruins"

RIVER_MOVE_COST_ALL_MP = True
RIVER_DEFENSE_BONUS = 0.25

# ------------------------------------------------------------ factions ----

FACTION_ROSTER: list[dict] = [
    {"id": "aurelia", "name": "Aurelian Republic", "personality": "expansionist",
     "color": 1, "border_glyph": "*", "city_names": ["Aldor", "Veya", "Corinium",
     "Sarnath", "Lucera", "Mirenne", "Ostia", "Valmont", "Tarsis", "Elmsworth"]},
    {"id": "khorvash", "name": "Khorvash Horde", "personality": "aggressive",
     "color": 2, "border_glyph": "#", "city_names": ["Khorvash", "Ulgar", "Zharr",
     "Grimtol", "Varnak", "Skarn", "Bloodmoor", "Ragnvald", "Drokh", "Karzag"]},
    {"id": "thalassia", "name": "Thalassian League", "personality": "builder",
     "color": 3, "border_glyph": "+", "city_names": ["Thalassia", "Meridon",
     "Cape Siron", "Wavecrest", "Selkis", "Brinemouth", "Pearlharbor",
     "Saltmere", "Glassbay", "Loranti"]},
    {"id": "vyrendell", "name": "Vyrendell Courts", "personality": "diplomat",
     "color": 4, "border_glyph": "=", "city_names": ["Vyrendell", "Iselle",
     "Ambreville", "Courtaine", "Lisandre", "Belrose", "Mirevaux", "Sarcelle",
     "Ondine", "Verchamps"]},
    {"id": "azkarad", "name": "Azkarad Sultanate", "personality": "aggressive",
     "color": 5, "border_glyph": "@", "city_names": ["Azkarad", "Samarkhaz",
     "Qadir", "Zephyrion", "Almahar", "Tashkent", "Ras Elid", "Qasrun",
     "Duneveil", "Mirajar"]},
    {"id": "nimbreth", "name": "Nimbreth Enclaves", "personality": "expansionist",
     "color": 6, "border_glyph": "&", "city_names": ["Nimbreth", "Elderwood",
     "Fernhollow", "Silverleaf", "Mosswarden", "Thornwick", "Glendale",
     "Rooksnest", "Alderfen", "Hartvale"]},
    {"id": "solmark", "name": "Solmark Compact", "personality": "builder",
     "color": 7, "border_glyph": "%", "city_names": ["Solmark", "Meridian",
     "Highforge", "Anvilgate", "Coppervein", "Steelspire", "Gearholm",
     "Foundry", "Slagport", "Ironhold"]},
    {"id": "drakorien", "name": "Drakorien Thrones", "personality": "diplomat",
     "color": 8, "border_glyph": "?", "city_names": ["Drakorien", "Wyrmgarde",
     "Scalespire", "Ashenhold", "Verminx", "Gloamvale", "Emberrest",
     "Nightspire", "Cindral", "Umbrage"]},
]
BARBARIAN_FACTION_ID = "barbarians"

STARTING_GOLD = 40
STARTING_UNITS = ("warrior", "settler", "worker", "explorer")

# ------------------------------------------------------------- cities ----

MIN_CITY_DISTANCE = 3
CITY_MAX_HP = 100
CITY_BASE_DEFENSE = 8.0
CITY_CAPTURE_HP_FRAC = 0.15
CITY_CENTER_YIELDS = {"food": 2, "prod": 1, "gold": 1, "science": 2, "culture": 1}
CITY_YIELD_PER_POP = {"food": 0.0, "prod": 0.5, "gold": 0.4, "science": 0.5,
                      "culture": 0.1}
CITY_CENTER_SCIENCE = CITY_CENTER_YIELDS["science"]
CITY_SCIENCE_PER_POP = CITY_YIELD_PER_POP["science"]
CITY_FOOD_BASE = 12.0
CITY_FOOD_GROWTH_EXP = 1.4
CITY_GROWTH_FOOD_CARRY = 0.34
STARVATION_PENALTY_POP = 1
WORKED_TILES_PER_POP = 1

UNHAPPY_OUTPUT_PENALTY = 0.25
REBEL_THRESHOLD = -5
HAPPINESS_CITY_COUNT_WEIGHT = 1.0
HAPPINESS_POP_WEIGHT = 0.5
HAPPINESS_WAR_WEARINESS_WEIGHT = 1.0
HAPPINESS_LUXURIES_BASE = 2
HAPPINESS_CLAMPI = (-20, 20)

CULTURE_BORDER_GROWTH = 12
CULTURE_PER_POP = 0.2

# ------------------------------------------------------------- economy ----

RUSH_BUY_GOLD_PER_HAMMER = 4
RUSH_BUY_MIN_GOLD = 20
RUSH_BUY_DOUBLING = 2.0
WONDER_FAIL_GOLD_FRAC = 0.3
PRODUCTION_OVERFLOW_CARRY = 1.0

TRADE_ROUTE_MAX_PER_CITY = 3
TRADE_ROUTE_GOLD_PER_DISTANCE = 0.6
TRADE_ROUTE_POP_SCALE = 0.4
TRADE_ROUTE_BASE_GOLD = 2.0

GOLD_PER_POP_TAX = 0.4
UNIT_UPKEEP_DEFAULT = 1
BUILDING_UPKEEP_DEFAULT = 1
DISBAND_OLDEST_WEAKEST = True
SCIENCE_CITY_PENALTY = 0.03
ERA_SCIENCE_MULTIPLIERS = (1.0, 1.35, 1.75, 2.20, 2.75)

IMPROVEMENTS: dict[str, dict] = {
    "road":        {"name": "Road", "turns": 1, "glyph": "=",
                    "terrains": None, "resource": None, "tech": None,
                    "yields": {}, "move_modifier": 0.5},
    "farm":        {"name": "Farm", "turns": 3, "glyph": "f",
                    "terrains": ("plains", "grassland", "desert"),
                    "resource": "fertile", "tech": "agriculture",
                    "yields": {"food": 1}},
    "mine":        {"name": "Mine", "turns": 4, "glyph": "m",
                    "terrains": ("hills",), "resource": "iron",
                    "tech": "mining", "yields": {"prod": 1}},
    "lumber_camp": {"name": "Lumber Camp", "turns": 3, "glyph": "l",
                    "terrains": ("forest",), "resource": None,
                    "tech": "mining", "yields": {"prod": 1}},
    "pasture":     {"name": "Pasture", "turns": 3, "glyph": "p",
                    "terrains": ("plains", "grassland"), "resource": "horses",
                    "tech": "animal_husbandry", "yields": {"food": 1, "prod": 1}},
    "well":        {"name": "Well", "turns": 4, "glyph": "w",
                    "terrains": ("plains", "desert", "tundra"), "resource": "oil",
                    "tech": "combustion", "yields": {"prod": 2}},
}

# ---------------------------------------------------------------- tech ----

TECH_ERA_COUNT = 5
SCIENCE_MIN_ERA_TRADE_GAP = 1
TECH_TRADE_MAX_PER_ERA = 2

# -------------------------------------------------------------- combat ----

COMBAT_K = 3.0
COMBAT_WIN_PROB_MIN = 0.05
COMBAT_WIN_PROB_MAX = 0.95
COMBAT_ROUNDS = 3
COMBAT_BASE_DAMAGE = 30.0
DAMAGE_MIN_FRAC = 0.10
DAMAGE_MAX_FRAC = 0.90
RANGED_COUNTER_FRAC = 0.25
FORTIFY_BONUS_PER_TURN = 0.10
FORTIFY_BONUS_CAP = 0.40
FORTIFY_INSTANT_BONUS = 0.10
VETERAN_BONUS_PER_LEVEL = 0.10
FLANK_BONUS = 0.15
FLANK_CAP = 0.30
EMBARK_DEFENSE_PENALTY = 0.50
ZOC_STOPS_MOVEMENT = True
CITY_GARRISON_STRENGTH_FRAC = 0.5
CITY_SHELL_DAMAGE = 15.0
XP_PER_ATTACK = 5
XP_KILL_BONUS = 10
XP_PER_LEVEL = (10, 25, 50, 90, 140, 200)
MAX_PROMOTIONS = 6

PROMOTIONS: list[dict] = [
    {"id": "shock", "name": "Shock", "desc": "+15% attack strength",
     "modifiers": {"attack_bonus": 0.15}},
    {"id": "bulwark", "name": "Bulwark", "desc": "+15% defense strength",
     "modifiers": {"defense_bonus": 0.15}},
    {"id": "march", "name": "March", "desc": "+1 movement",
     "modifiers": {"movement_bonus": 1.0}},
    {"id": "scout_craft", "name": "Scout Craft", "desc": "+1 vision",
     "modifiers": {"vision_bonus": 1.0}},
    {"id": "drill", "name": "Drill", "desc": "+10% combat strength",
     "modifiers": {"combat_bonus": 0.10}},
    {"id": "medic", "name": "Medic", "desc": "Heals +5 HP per turn",
     "modifiers": {"healing": 5.0}},
]

# ----------------------------------------------------------- diplomacy ----

RELATION_MIN = -100
RELATION_MAX = 100
RELATION_DECAY_INTERVAL = 5
RELATION_DECAY_STEP = 1
RELATION_BORDER_TENSION = 2
RELATION_BROKEN_TREATY = -40
RELATION_OPEN_BORDERS = 1
RELATION_TRADE_BONUS = 1
RELATION_SHARED_ENEMY = 10
RELATION_STRENGTH_RATIO_WEIGHT = 10.0
RELATION_DENOUNCE = -15
RELATION_DEMAND_TRIBUTE = -10
RELATION_PEACE_ACCEPT = -20
RELATION_WAR_THRESHOLD = -60
RELATION_DECLARATION_PENALTY = -10
ALLIANCE_PEACE_BREAK_PENALTY = -25
WAR_WEARINESS_PER_WAR_TURN = 0.1
TECH_TRADE_GOLD_PER_COST = 2.0

# -------------------------------------------------------- barbarians ----

BARB_TILES_PER_CAMP = 40
BARB_SPAWN_INTERVAL = 15
BARB_MAX_PER_CAMP = 2
BARB_GLOBAL_UNIT_CAP = 60
BARB_CLEAR_REWARD_GOLD = 40
BARB_RAID_GOLD_FRACTION = 0.25
BARB_UNIT_UPGRADE_ERAS = (3, 5)

# -------------------------------------------------------------- events ----

EVENT_CHANCE = 0.10
EVENT_COOLDOWN = 4

# ------------------------------------------------------------- victory ----

CULTURE_TARGET_BASE = {"tiny": 320, "small": 460, "medium": 560, "large": 800}
CULTURE_TARGET_PER_OPPONENT = 60
CULTURE_VICTORY_WONDERS = 2
SCORE_WEIGHTS = {"pop": 4.0, "cities": 12.0, "techs": 6.0, "territory": 0.4,
                 "wonders": 30.0, "kills": 4.0, "gold": 0.08}
SCORE_CAPS = {"pop": 400, "cities": 200, "techs": 400, "territory": 300,
              "wonders": 240, "kills": 200, "gold": 100}

# ----------------------------------------------------------------- ai ----

AI_SETTLER_TARGET_CITIES = 6
AI_MAX_EXPLORE_PER_TURN = 4
AI_STRIKE_MIN_FORCE = 3
AI_WOUND_HP_FRAC = 0.35
AI_BELIEF_DECAY = 40

DIFFICULTY_SETTINGS: dict[str, dict] = {
    # yield_mult scales AI income; cost_mult scales AI production costs;
    # combat_mult scales AI combat strength; planning_depth: 1 = greedy,
    # 2 = strike-force assembly one turn ahead.  Vision is never scaled.
    "easy":   {"yield_mult": 0.8, "cost_mult": 1.2, "combat_mult": 0.9,
               "planning_depth": 1, "settler_target": 4},
    "normal": {"yield_mult": 1.0, "cost_mult": 1.0, "combat_mult": 1.0,
               "planning_depth": 1, "settler_target": 6},
    "hard":   {"yield_mult": 1.3, "cost_mult": 0.9, "combat_mult": 1.1,
               "planning_depth": 2, "settler_target": 7},
    "brutal": {"yield_mult": 1.6, "cost_mult": 0.8, "combat_mult": 1.25,
               "planning_depth": 2, "settler_target": 8},
}
DIFFICULTIES = tuple(DIFFICULTY_SETTINGS)

RUIN_REWARDS = (
    {"kind": "gold", "amount": 40, "weight": 30},
    {"kind": "science", "amount": 25, "weight": 25},
    {"kind": "culture", "amount": 15, "weight": 15},
    {"kind": "unit", "unit_type": "warrior", "weight": 10},
    {"kind": "pop", "amount": 1, "weight": 10},
    {"kind": "heal", "amount": 50, "weight": 5},
    {"kind": "tech", "weight": 5},
)
RUIN_TECH_TIER_WINDOW = 2

# ---------------------------------------------------------------- paths ----

CONTENT_DIR = Path(__file__).resolve().parent / "data"


def _xdg_dir(env_var: str, default: str) -> Path:
    base = os.environ.get(env_var) or str(Path.home() / default)
    return Path(base)


def get_data_home() -> Path:
    return _xdg_dir("XDG_DATA_HOME", ".local/share") / "dominion"


def get_saves_dir() -> Path:
    return get_data_home() / "saves"


def get_logs_dir() -> Path:
    return get_data_home() / "logs"


def get_config_home() -> Path:
    return _xdg_dir("XDG_CONFIG_HOME", ".config") / "dominion"


def get_settings_path() -> Path:
    return get_config_home() / "settings.json"


def map_culture_target(map_size: str, num_opponents: int) -> int:
    base = CULTURE_TARGET_BASE.get(map_size, CULTURE_TARGET_BASE["medium"])
    return int(base + CULTURE_TARGET_PER_OPPONENT * max(0, num_opponents))
