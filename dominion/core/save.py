"""Atomic saves, version migrations, and settings persistence."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Callable

from dominion import config
from dominion.core.game import GameState


class SaveError(Exception):
    pass


class SaveVersionError(SaveError):
    pass


MIGRATIONS: dict[int, Callable[[dict], dict]] = {}

DEFAULT_SETTINGS: dict = {
    "color_mode": "color",
    "autosave_interval": config.AUTOSAVE_INTERVAL,
    "confirm_quit": True,
    "keybindings": {},
}

_UNIT_V1_DEFAULTS = {
    "promotions": [], "fortified_turns": 0, "sentry": False, "embarked": False,
    "ranged_attacked_this_turn": False, "goto_target": None,
    "worker_task": None, "worker_turns_left": 0, "created_turn": 0,
    "ai_role": None, "promotion_choices": [],
}
_CITY_V1_DEFAULTS = {
    "wonders": [], "production_overflow": 0.0, "manual_tiles": [],
    "rush_buys_this_turn": 0, "attacked_this_turn": False, "happiness": 0.0,
    "founded_turn": 0, "is_capital": False, "food_bucket": 0.0,
}
_FACTION_V1_DEFAULTS = {
    "border_glyph": "*", "war_weariness": {}, "kills": 0,
    "science_project_done": False, "city_name_idx": 0,
    "culture_total": 0.0, "culture_per_turn": 0.0, "science_stored": 0.0,
    "current_tech": None,
}


def _migrate_v1_to_v2(data: dict) -> dict:
    for unit in data.get("units", {}).values():
        for key, default in _UNIT_V1_DEFAULTS.items():
            unit.setdefault(key, default)
    for city in data.get("cities", {}).values():
        for key, default in _CITY_V1_DEFAULTS.items():
            city.setdefault(key, default)
    for faction in data.get("factions", {}).values():
        for key, default in _FACTION_V1_DEFAULTS.items():
            faction.setdefault(key, default)
    data.setdefault("score_history", [])
    data.setdefault("pending_event", None)
    data["save_version"] = 2
    return data


MIGRATIONS[1] = _migrate_v1_to_v2


def migrate_save_data(data: dict) -> dict:
    if not isinstance(data, dict):
        raise SaveError("root must be JSON object")
    if "save_version" not in data:
        raise SaveVersionError("save has no version marker")
    version = int(data["save_version"])
    if version < 1 or version > config.SAVE_VERSION:
        raise SaveVersionError(
            f"unsupported save version {version} "
            f"(this build supports 1..{config.SAVE_VERSION})")
    while version < config.SAVE_VERSION:
        migration = MIGRATIONS.get(version)
        if migration is None:
            raise SaveVersionError(f"no migration from version {version}")
        data = migration(data)
        version = int(data["save_version"])
    return data


def save_game(state: GameState, path: str | Path) -> Path:
    """Atomic save: write *.tmp, fsync, then os.replace onto the target."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    payload = json.dumps(state.to_dict(), indent=1, default=repr)
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)
    return path


def load_game(path: str | Path) -> GameState:
    path = Path(path)
    if not path.exists():
        raise SaveError(f"save file '{path}' not found")
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SaveError(f"save file '{path}' is corrupt: {exc}") from exc
    if not isinstance(data, dict):
        raise SaveError("root must be JSON object")
    data = migrate_save_data(data)
    return GameState.from_dict(data)


def autosave_path(name: str = "autosave") -> Path:
    return config.get_saves_dir() / f"{name}.json"


def quicksave_path(name: str = "quicksave") -> Path:
    return config.get_saves_dir() / f"{name}.json"


# --------------------------------------------------------------- settings ----

def validate_settings(settings: dict) -> dict:
    """Known keys are coerced to valid values; unknown keys are dropped."""
    out: dict = {}
    if not isinstance(settings, dict):
        return dict(DEFAULT_SETTINGS)
    mode = settings.get("color_mode", DEFAULT_SETTINGS["color_mode"])
    out["color_mode"] = mode if mode in ("color", "mono", "colorblind") \
        else DEFAULT_SETTINGS["color_mode"]
    interval = settings.get("autosave_interval",
                            DEFAULT_SETTINGS["autosave_interval"])
    if isinstance(interval, bool) or not isinstance(interval, int) or interval < 1:
        interval = DEFAULT_SETTINGS["autosave_interval"]
    out["autosave_interval"] = interval
    confirm = settings.get("confirm_quit", DEFAULT_SETTINGS["confirm_quit"])
    if isinstance(confirm, bool):
        out["confirm_quit"] = confirm
    elif isinstance(confirm, str) and confirm.lower() in ("yes", "true", "1"):
        out["confirm_quit"] = True
    elif isinstance(confirm, str) and confirm.lower() in ("no", "false", "0"):
        out["confirm_quit"] = False
    else:
        out["confirm_quit"] = DEFAULT_SETTINGS["confirm_quit"]
    keybindings = settings.get("keybindings", {})
    out["keybindings"] = dict(keybindings) if isinstance(keybindings, dict) \
        else dict(DEFAULT_SETTINGS["keybindings"])
    return out


def save_settings(settings: dict, path: str | Path | None = None) -> Path:
    path = Path(path) if path else config.get_settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(validate_settings(settings), indent=2),
                   encoding="utf-8")
    os.replace(tmp, path)
    return path


def load_settings(path: str | Path | None = None) -> dict:
    path = Path(path) if path else config.get_settings_path()
    if not path.exists():
        return dict(DEFAULT_SETTINGS)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return dict(DEFAULT_SETTINGS)
    if not isinstance(data, dict):
        return dict(DEFAULT_SETTINGS)
    return validate_settings(data)


def list_saves() -> list[dict]:
    """Rows describing saves in the XDG saves directory."""
    saves_dir = config.get_saves_dir()
    if not saves_dir.exists():
        return []
    rows = []
    for file in sorted(saves_dir.glob("*.json")):
        row = {"name": file.stem, "path": str(file)}
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
            row["turn"] = data.get("turn")
            row["save_version"] = data.get("save_version")
            row["seed"] = data.get("seed")
        except (json.JSONDecodeError, OSError):
            row["turn"] = None
        rows.append(row)
    return rows
