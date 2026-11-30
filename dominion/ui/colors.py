"""Colour pairs, mono mode, and colour-blind border glyphs.

Safe to call before curses is initialised: every helper degrades to 0.
"""

from __future__ import annotations

import curses

from dominion import config

_TERRAIN_PAIR_BASE = 16
_UI_PAIR_BASE = 40
_pair_counter = {"next": 1}
_pairs: dict[tuple[int, int], int] = {}
_initialized = {"ok": False}

TERRAIN_COLORS = {
    "deep_ocean": curses.COLOR_BLUE,
    "shallow": curses.COLOR_CYAN,
    "plains": curses.COLOR_YELLOW,
    "grassland": curses.COLOR_GREEN,
    "forest": curses.COLOR_GREEN,
    "hills": curses.COLOR_YELLOW,
    "mountains": curses.COLOR_WHITE,
    "desert": curses.COLOR_YELLOW,
    "swamp": curses.COLOR_MAGENTA,
    "tundra": curses.COLOR_WHITE,
}
UI_COLORS = {
    "title": curses.COLOR_CYAN,
    "cursor": curses.COLOR_RED,
    "good": curses.COLOR_GREEN,
    "bad": curses.COLOR_RED,
    "panel": curses.COLOR_YELLOW,
    "log": curses.COLOR_WHITE,
    "unknown": curses.COLOR_WHITE,
}


def init_colors() -> bool:
    """Initialise curses colour pairs once.  Returns True on success."""
    if _initialized["ok"]:
        return True
    try:
        if not curses.has_colors():
            return False
        curses.start_color()
        curses.use_default_colors()
        for name, fg in TERRAIN_COLORS.items():
            _pair(16 + len(_pairs), fg, -1)
        for name, fg in UI_COLORS.items():
            _pair(40 + len(UI_COLORS) - len([k for k in UI_COLORS
                                             if k not in _pairs]), fg, -1)
        _initialized["ok"] = True
        return True
    except curses.error:
        return False


def _pair(index: int, fg: int, bg: int) -> int:
    key = (fg, bg)
    if key not in _pairs:
        try:
            if _pair_counter["next"] < curses.COLOR_PAIRS:
                curses.init_pair(_pair_counter["next"], fg, bg)
                _pairs[key] = _pair_counter["next"]
                _pair_counter["next"] += 1
            else:
                return 0
        except curses.error:
            return 0
    return curses.color_pair(_pairs[key])


def terrain_attr(terrain: str, mono: bool = False) -> int:
    if mono:
        return 0
    fg = TERRAIN_COLORS.get(terrain)
    if fg is None:
        return 0
    return _pair(fg, -1)


def ui_attr(which: str, mono: bool = False) -> int:
    if mono:
        return 0
    fg = UI_COLORS.get(which, curses.COLOR_WHITE)
    return _pair(fg, -1)


def faction_attr(faction_id: str, mono: bool = False) -> int:
    if mono:
        return 0
    entry = next((f for f in config.FACTION_ROSTER if f["id"] == faction_id),
                 None)
    fg = entry["color"] if entry else curses.COLOR_WHITE
    return _pair(fg, -1)


COLORBLIND_BORDERS = {entry["id"]: entry["border_glyph"]
                      for entry in config.FACTION_ROSTER}
COLORBLIND_BORDERS[config.BARBARIAN_FACTION_ID] = "o"


def colorblind_border(faction_id: str) -> str:
    return COLORBLIND_BORDERS.get(faction_id, "?")


def glyph_for_terrain(terrain: str, mono: bool = False) -> str:
    spec = config.TERRAINS.get(terrain)
    return spec["glyph"] if spec else "?"
