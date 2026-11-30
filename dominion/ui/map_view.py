"""Viewport, map drawing, and minimap."""

from __future__ import annotations

import curses

from dominion import config


class Viewport:
    def __init__(self, width: int, height: int, map_width: int = 0,
                 map_height: int = 0) -> None:
        self.width = max(1, width)
        self.height = max(1, height)
        self.x = 0
        self.y = 0
        self.map_width = map_width
        self.map_height = map_height

    def scroll_to(self, x: int, y: int) -> None:
        """Center the view on (x, y), clamped to the map (and >= 0)."""
        self.x = x - self.width // 2
        self.y = y - self.height // 2
        self.clamp()

    def clamp(self, map_width: int | None = None,
              map_height: int | None = None) -> None:
        mw = map_width if map_width is not None else self.map_width
        mh = map_height if map_height is not None else self.map_height
        self.x = max(0, self.x)
        self.y = max(0, self.y)
        if mw:
            self.x = min(self.x, max(0, mw - self.width))
        if mh:
            self.y = min(self.y, max(0, mh - self.height))

    def contains(self, x: int, y: int) -> bool:
        return self.x <= x < self.x + self.width and \
            self.y <= y < self.y + self.height


TERRAIN_GLYPHS = {name: spec["glyph"] for name, spec in config.TERRAINS.items()}
FOG_GLYPH = " "
REMEMBERED_DIM = True


def tile_glyph(state, x: int, y: int, faction_id: str,
               colorblind: bool = False) -> str:
    """Glyph for a tile as seen by a faction (fog applied)."""
    vision = state.visions.get(faction_id)
    if vision is None:
        return FOG_GLYPH
    tile = state.terrain.get(x, y)
    if (x, y) not in vision.explored:
        return FOG_GLYPH
    city = state.city_at(x, y) if (x, y) in vision.visible else None
    if city is not None:
        entry = next((f for f in config.FACTION_ROSTER
                      if f["id"] == city.faction_id), None)
        return entry["border_glyph"] if entry else "*"
    if (x, y) in vision.visible:
        units = state.units_at(x, y)
        if units:
            spec = state.content.units[units[0].unit_type]
            return spec["glyph"]
    glyph = TERRAIN_GLYPHS.get(tile.terrain, "?")
    if colorblind and (x, y) in vision.visible:
        owner = state.tile_owner(x, y)
        if owner and owner != config.BARBARIAN_FACTION_ID:
            from dominion.ui.colors import colorblind_border
            return colorblind_border(owner)
    return glyph


def minimap(state, faction_id: str, width: int = 18, height: int = 7) -> list[str]:
    """Compact map overview, redrawn once per turn."""
    vision = state.visions.get(faction_id)
    rows = []
    gw, gh = state.terrain.width, state.terrain.height
    for ry in range(height):
        row_chars = []
        for rx in range(width):
            x = rx * gw // width
            y = ry * gh // height
            if vision is None or (x, y) not in vision.explored:
                row_chars.append(" ")
                continue
            tile = state.terrain.get(x, y)
            city = state.city_at(x, y)
            if city is not None:
                row_chars.append("C")
            elif any(u.faction_id == faction_id for u in state.units_at(x, y)):
                row_chars.append("U")
            elif tile.is_water:
                row_chars.append("~")
            elif tile.terrain == "mountains":
                row_chars.append("^")
            elif tile.terrain == "forest":
                row_chars.append("T")
            elif tile.terrain == "hills":
                row_chars.append("n")
            else:
                row_chars.append(".")
        rows.append("".join(row_chars))
    return rows


def draw_map(stdscr, state, faction_id: str, vp: Viewport, cursor,
             mono: bool = False, colorblind: bool = False) -> None:
    from dominion.ui.colors import faction_attr, terrain_attr
    vision = state.visions.get(faction_id)
    for row in range(vp.height):
        y = vp.y + row
        for col in range(vp.width):
            x = vp.x + col
            if y >= state.terrain.height or x >= state.terrain.width:
                continue
            glyph = tile_glyph(state, x, y, faction_id, colorblind)
            if (x, y) not in (vision.explored if vision else set()):
                attr = 0
            elif (x, y) in (vision.visible if vision else set()):
                owner = state.tile_owner(x, y)
                attr = faction_attr(owner, mono) if owner else \
                    terrain_attr(state.terrain.get(x, y).terrain, mono)
            else:
                attr = curses_dim() if not mono else 0
            if (x, y) == (cursor[0], cursor[1]):
                attr = faction_attr(faction_id, mono) or curses.A_REVERSE
                glyph = "X" if glyph == " " else glyph
            _safe_addstr(stdscr, row, col, glyph, attr)


def curses_dim() -> int:
    try:
        return curses.A_DIM
    except AttributeError:  # pragma: no cover
        return 0


def _safe_addstr(stdscr, y: int, x: int, text: str, attr: int = 0) -> None:
    try:
        stdscr.addstr(y, x, text, attr)
    except curses.error:
        pass
