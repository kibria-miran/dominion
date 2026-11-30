"""Single JSON content loader with hand-rolled schema validation.

Units, buildings, techs, events, and wonders live in ``dominion/data/*.json``.
Adding content must never require touching Python.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dominion import config

UNIT_CLASSES = ("melee", "ranged", "cavalry", "siege", "naval", "civilian",
                "explorer")
UNIT_DOMAINS = ("land", "sea", "air")
UNLOCK_KINDS = ("units", "buildings", "wonders", "improvements")

_UNIT_REQUIRED_INTS = ("attack", "defense", "vision", "range", "upkeep")
_UNIT_POSITIVE_INTS = ("max_hp", "cost")


class ContentValidationError(ValueError):
    pass


@dataclass
class Content:
    units: dict[str, dict] = field(default_factory=dict)
    buildings: dict[str, dict] = field(default_factory=dict)
    techs: dict[str, dict] = field(default_factory=dict)
    events: dict[str, dict] = field(default_factory=dict)
    wonders: dict[str, dict] = field(default_factory=dict)


def _fail(message: str) -> None:
    raise ContentValidationError(message)


def _load_list(path: Path, kind: str) -> list[dict]:
    if not path.exists():
        _fail(f"missing content file: {path.name}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        _fail(f"{kind}.json is not valid JSON: {exc}")
    if not isinstance(data, list):
        _fail(f"{kind}.json root must be a JSON list")
    for entry in data:
        if not isinstance(entry, dict):
            _fail(f"{kind}.json entries must be JSON objects")
    return data


def _require_str(entry: dict, key: str, kind: str, idx: int) -> str:
    value = entry.get(key)
    if not isinstance(value, str) or not value.strip():
        _fail(f"{kind}[{idx}] field '{key}' must be a non-empty string")
    return value


def _require_int(entry: dict, key: str, kind: str, idx: int,
                 minimum: int | None = None) -> int:
    value = entry.get(key)
    if not isinstance(value, int) or isinstance(value, bool):
        _fail(f"{kind}[{idx}] field '{key}' must be an integer")
    if minimum is not None and value < minimum:
        _fail(f"{kind}[{idx}] field '{key}' must be >= {minimum}")
    return value


def _optional_ref(entry: dict, key: str, kind: str, idx: int) -> str | None:
    value = entry.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        _fail(f"{kind}[{idx}] field '{key}' must be a string or null")
    return value


def _validate_units(raw: list[dict]) -> dict[str, dict]:
    units: dict[str, dict] = {}
    for idx, entry in enumerate(raw):
        uid = _require_str(entry, "id", "unit", idx)
        if uid in units:
            _fail(f"duplicate unit id '{uid}'")
        _require_str(entry, "name", "unit", idx)
        glyph = entry.get("glyph")
        if not isinstance(glyph, str) or len(glyph) != 1:
            _fail(f"unit '{uid}' glyph must be a single character")
        if entry.get("unit_class") not in UNIT_CLASSES:
            _fail(f"unit '{uid}' has invalid unit_class")
        if entry.get("domain") not in UNIT_DOMAINS:
            _fail(f"unit '{uid}' has invalid domain")
        for key in _UNIT_REQUIRED_INTS:
            _require_int(entry, key, "unit", idx, minimum=0)
        for key in _UNIT_POSITIVE_INTS:
            _require_int(entry, key, "unit", idx, minimum=1)
        if not isinstance(entry.get("move"), (int, float)) or entry["move"] < 0:
            _fail(f"unit '{uid}' field 'move' must be a non-negative number")
        abilities = entry.get("abilities", [])
        if not isinstance(abilities, list):
            _fail(f"unit '{uid}' abilities must be a list")
        units[uid] = entry
    return units


def _validate_buildings(raw: list[dict]) -> dict[str, dict]:
    buildings: dict[str, dict] = {}
    for idx, entry in enumerate(raw):
        bid = _require_str(entry, "id", "building", idx)
        if bid in buildings:
            _fail(f"duplicate building id '{bid}'")
        _require_str(entry, "name", "building", idx)
        _require_int(entry, "cost", "building", idx, minimum=1)
        _require_int(entry, "upkeep", "building", idx, minimum=0)
        effects = entry.get("effects", {})
        if not isinstance(effects, dict):
            _fail(f"building '{bid}' effects must be an object")
        buildings[bid] = entry
    return buildings


def _validate_wonders(raw: list[dict]) -> dict[str, dict]:
    wonders: dict[str, dict] = {}
    for idx, entry in enumerate(raw):
        wid = _require_str(entry, "id", "wonder", idx)
        if wid in wonders:
            _fail(f"duplicate wonder id '{wid}'")
        _require_str(entry, "name", "wonder", idx)
        _require_int(entry, "cost", "wonder", idx, minimum=1)
        effects = entry.get("effects", {})
        if not isinstance(effects, dict):
            _fail(f"wonder '{wid}' effects must be an object")
        wonders[wid] = entry
    return wonders


def _validate_events(raw: list[dict]) -> dict[str, dict]:
    events: dict[str, dict] = {}
    for idx, entry in enumerate(raw):
        eid = _require_str(entry, "id", "event", idx)
        if eid in events:
            _fail(f"duplicate event id '{eid}'")
        for key in ("title", "description"):
            _require_str(entry, key, "event", idx)
        _require_int(entry, "min_era", "event", idx, minimum=1)
        choices = entry.get("choices")
        if not isinstance(choices, list) or not choices:
            _fail(f"event '{eid}' needs at least one choice")
        for choice in choices:
            if not isinstance(choice, dict) or not choice.get("label"):
                _fail(f"event '{eid}' choices need labels")
            if not isinstance(choice.get("effects", {}), dict):
                _fail(f"event '{eid}' choice effects must be an object")
        events[eid] = entry
    return events


def _tech_unlocks(entry: dict, tid: str) -> dict:
    unlocks = entry.get("unlocks")
    if not isinstance(unlocks, dict):
        _fail(f"tech '{tid}' unlocks must be an object")
    for key in unlocks:
        if key not in UNLOCK_KINDS:
            _fail(f"tech '{tid}' has unknown unlock kind '{key}'")
    normalized = {kind: list(unlocks.get(kind, [])) for kind in UNLOCK_KINDS}
    for kind, ids in normalized.items():
        if not isinstance(ids, list):
            _fail(f"tech '{tid}' unlocks.{kind} must be a list")
    return normalized


def _validate_techs(raw: list[dict]) -> dict[str, dict]:
    techs: dict[str, dict] = {}
    for idx, entry in enumerate(raw):
        tid = _require_str(entry, "id", "tech", idx)
        if tid in techs:
            _fail(f"duplicate tech id '{tid}'")
        _require_str(entry, "name", "tech", idx)
        era = _require_int(entry, "era", "tech", idx)
        if not 1 <= era <= config.TECH_ERA_COUNT:
            _fail(f"tech '{tid}' era must be in 1..{config.TECH_ERA_COUNT}")
        _require_int(entry, "cost", "tech", idx, minimum=1)
        prereqs = entry.get("prereqs")
        if not isinstance(prereqs, list):
            _fail(f"tech '{tid}' prereqs must be a list")
        modifiers = entry.get("modifiers", {})
        if not isinstance(modifiers, dict):
            _fail(f"tech '{tid}' modifiers must be an object")
        entry = dict(entry)
        entry["unlocks"] = _tech_unlocks(entry, tid)
        techs[tid] = entry
    return techs


def _cross_validate(content: Content) -> None:
    for tid, tech in content.techs.items():
        for prereq in tech["prereqs"]:
            if prereq not in content.techs:
                _fail(f"tech '{tid}' references missing prerequisite '{prereq}'")
        if not any(tech["unlocks"].values()) or tech.get("modifiers"):
            pass
        if not any(tech["unlocks"].values()) and not tech.get("modifiers"):
            _fail(f"tech '{tid}' has no unlock or modifier (dead end)")
        for kind, ref_kind, table in (
            ("units", "unit", content.units),
            ("buildings", "building", content.buildings),
            ("wonders", "wonder", content.wonders),
        ):
            for ref in tech["unlocks"][kind]:
                if ref not in table:
                    _fail(f"tech '{tid}' unlocks unknown {ref_kind} '{ref}'")
        for ref in tech["unlocks"]["improvements"]:
            if ref not in config.IMPROVEMENTS:
                _fail(f"tech '{tid}' unlocks unknown improvement '{ref}'")
    for table, kind in ((content.units, "unit"), (content.buildings, "building"),
                        (content.wonders, "wonder")):
        for item_id, entry in table.items():
            tech = entry.get("tech")
            if tech and tech not in content.techs:
                _fail(f"{kind} '{item_id}' references missing tech '{tech}'")
    for uid, entry in content.units.items():
        target = entry.get("upgrade_to")
        if target and target not in content.units:
            _fail(f"unit '{uid}' references bad upgrade target '{target}'")

    visiting: set[str] = set()
    done: set[str] = set()

    def visit(tid: str) -> None:
        if tid in visiting:
            _fail(f"tech cycle through '{tid}'")
        if tid in done:
            return
        visiting.add(tid)
        for prereq in content.techs[tid]["prereqs"]:
            visit(prereq)
        visiting.remove(tid)
        done.add(tid)

    for tid in content.techs:
        visit(tid)


def load_content(data_dir: str | Path | None = None) -> Content:
    directory = Path(data_dir) if data_dir else config.CONTENT_DIR
    content = Content(
        units=_validate_units(_load_list(directory / "units.json", "unit")),
        buildings=_validate_buildings(_load_list(directory / "buildings.json",
                                                 "building")),
        techs=_validate_techs(_load_list(directory / "techs.json", "tech")),
        events=_validate_events(_load_list(directory / "events.json", "event")),
        wonders=_validate_wonders(_load_list(directory / "wonders.json", "wonder")),
    )
    _cross_validate(content)
    return content


def content_counts(content: Content) -> dict[str, int]:
    return {"units": len(content.units), "buildings": len(content.buildings),
            "techs": len(content.techs), "events": len(content.events),
            "wonders": len(content.wonders)}


def summarize(content: Content) -> dict[str, Any]:
    return content_counts(content)
