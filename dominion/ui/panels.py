"""Top bar, side panel, log, and popups."""

from __future__ import annotations

from dominion import config
from dominion.ui.map_view import _safe_addstr


def top_bar_lines(state, faction_id: str) -> list[str]:
    faction = state.factions.get(faction_id)
    if faction is None:
        return [f"{config.GAME_NAME}"]
    from dominion.core import economy
    income = economy.faction_income(state, faction)
    from dominion.core.research import current_era
    era = current_era(state, faction)
    happiness = "ok"
    cities = state.faction_cities(faction_id)
    if cities:
        worst = min(cities, key=lambda c: c.happiness)
        happiness = f"{worst.happiness:+.0f}"
    header = (f"{faction.name}   Turn {state.turn}/{state.max_turns}   "
              f"Gold {faction.gold:.0f} ({income['gold']:+.1f})   "
              f"Science {income['science']:+.1f}   "
              f"Culture {income['culture']:+.1f}   "
              f"Happiness {happiness}   Era {era}")
    victory_line = f"Victory: turn limit {state.max_turns}"
    return [header[: config.MIN_TERM_COLS - 1], victory_line]


def side_panel_lines(state, faction_id: str, cursor) -> list[str]:
    lines: list[str] = []
    x, y = cursor
    if not state.terrain.in_bounds(x, y):
        return ["(off map)"]
    tile = state.terrain.get(x, y)
    vision = state.visions.get(faction_id)
    known = vision is not None and (x, y) in vision.explored
    lines.append(f"Tile ({x},{y})")
    if not known:
        lines.append("unexplored")
        return lines
    lines.append(f"terrain: {tile.terrain}")
    if tile.river:
        lines.append("river")
    if tile.resource:
        lines.append(f"resource: {tile.resource}")
    owner = state.tile_owner(x, y)
    if owner:
        lines.append(f"territory: {state.factions[owner].name}")
    city = state.city_at(x, y)
    if city is not None and ((x, y) in vision.visible or
                             city.faction_id == faction_id):
        lines.append(f"city: {city.name} (pop {city.pop})")
        lines.append(f"hp {city.hp}/{city.max_hp} buildings "
                     f"{len(city.buildings)}")
    visible = (x, y) in vision.visible
    if visible:
        for unit in state.units_at(x, y):
            spec = state.content.units[unit.unit_type]
            lines.append(f"unit: {spec['name']} ({unit.faction_id}) "
                         f"hp {unit.hp}/{unit.max_hp} mp {unit.mp:.0f}")
    return lines


def log_lines(state, count: int = 5) -> list[str]:
    return state.log[-count:]


def draw_panels(stdscr, state, faction_id: str, cursor, vp, height: int,
                width: int, mono: bool = False) -> None:
    from dominion.ui.colors import ui_attr
    attr = ui_attr("panel", mono)
    for i, line in enumerate(top_bar_lines(state, faction_id)):
        _safe_addstr(stdscr, i, 0, line[: width - 1], attr)
    panel_x = min(width - 30, vp.width + 1)
    side = side_panel_lines(state, faction_id, cursor)
    for i, line in enumerate(side[: height - 8]):
        _safe_addstr(stdscr, i + 3, panel_x, line[:29], attr)
    for i, line in enumerate(log_lines(state, 4)):
        _safe_addstr(stdscr, height - 5 + i, 0, line[: width - 1],
                     ui_attr("log", mono))
    hints = ("hjkl/arrows move - Enter select - Space next - e end turn "
             "- ? help - q quit")
    _safe_addstr(stdscr, height - 1, 0, hints[: width - 1], attr)


def draw_popup(stdscr, title: str, lines: list[str], height: int, width: int,
               mono: bool = False) -> None:
    from dominion.ui.colors import ui_attr
    box_w = min(width - 4, max(len(title) + 4,
                               max((len(l) for l in lines), default=0) + 4))
    box_h = min(height - 2, len(lines) + 4)
    x0 = (width - box_w) // 2
    y0 = (height - box_h) // 2
    attr = ui_attr("title", mono)
    _safe_addstr(stdscr, y0, x0, title[: box_w - 2], attr)
    for i, line in enumerate(lines[: box_h - 3]):
        _safe_addstr(stdscr, y0 + 1 + i, x0, line[: box_w - 1], 0)
