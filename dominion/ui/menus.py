"""City, production, tech, diplomacy, help, event, and end screens."""

from __future__ import annotations

from dominion import config
from dominion.ui.map_view import _safe_addstr


def tech_tree_lines(state, faction_id: str, selected: int = 0) -> list[str]:
    from dominion.core.research import available_techs, current_era
    faction = state.factions[faction_id]
    lines = [f"Technology - era {current_era(state, faction)} - "
             f"current: {faction.current_tech or 'none'}", ""]
    known = set(faction.techs)
    avail = set(available_techs(state, faction))
    for tid in sorted(state.content.techs):
        tech = state.content.techs[tid]
        marker = "[x]" if tid in known else ("[>]" if tid == faction.current_tech
                                             else ("[ ]" if tid in avail
                                                   else "[ ]"))
        prereq_names = ",".join(state.content.techs[p]["name"]
                                for p in tech["prereqs"]) or "-"
        cost = int(tech["cost"] * config.ERA_SCIENCE_MULTIPLIERS[tech["era"] - 1])
        lines.append(f"{marker} {tech['name']} (e{tech['era']}, {cost}) "
                     f"prereqs: {prereq_names}")
    return lines


def diplomacy_lines(state, faction_id: str, selected: int = 0) -> list[str]:
    lines = ["Diplomacy", ""]
    others = [f for f in state.factions.values()
              if f.id != faction_id and not f.is_barbarian]
    for i, other in enumerate(others):
        rel = state.get_relation(faction_id, other.id)
        status = rel.state if rel.met else "not met"
        reason = rel.last_reason or ""
        lines.append(f"{'> ' if i == selected else '  '}{other.name}: "
                     f"{status} ({rel.score:+d}) {reason}")
    lines.append("")
    lines.append("W war  P peace  O open borders  A alliance  T trade tech")
    lines.append("X denounce  D demand tribute  Esc back")
    return lines


def city_screen_lines(state, city) -> list[str]:
    from dominion.core.economy import city_yields, city_happiness
    yields = city_yields(state, city)
    lines = [
        f"{city.name} (pop {city.pop}) - {state.factions[city.faction_id].name}",
        f"yields: food {yields['food']:.1f} prod {yields['prod']:.1f} "
        f"gold {yields['gold']:.1f} science {yields['science']:.1f} "
        f"culture {yields['culture']:.1f}",
        f"happiness: {city.happiness:+.1f}",
        "buildings: " + (", ".join(city.buildings) or "none"),
        "wonders: " + (", ".join(city.wonders) or "none"),
        "queue:",
    ]
    for i, item in enumerate(city.queue):
        lines.append(f"  {i + 1}. {item.kind} {item.item_id} "
                     f"{item.progress:.0f}/{item.cost:.0f}")
    return lines


def help_lines(keymap) -> list[str]:
    lines = [f"{config.GAME_NAME} - key bindings", ""]
    for key, action in sorted(keymap.bindings_for("map").items(),
                              key=lambda kv: (kv[1], kv[0])):
        label = ACTION_LABELS.get(action, action)
        lines.append(f"{key:>10}  {label}")
    lines.append("")
    lines.append("Esc returns from menus. See README.md for full details.")
    return lines


def end_screen_lines(state) -> list[str]:
    winner = state.factions.get(state.winner) if state.winner else None
    kind = (state.victory_type or "score").upper()
    title = "VICTORY" if winner is not None and not winner.is_barbarian \
        else "GAME OVER"
    lines = [f"=== {title}: {kind} ===", ""]
    if winner is not None:
        lines.append(f"{winner.name} prevails in {state.turn} turns.")
    from dominion.core.score import scoreboard
    lines.append("")
    lines.append("Final scoreboard:")
    for row in scoreboard(state):
        lines.append(f"  {row['name']}: {row['score']}"
                     f"{'' if row['alive'] else ' (eliminated)'}")
    lines.append("")
    lines.append("Enter new game - L load - Q quit")
    for fid, history in _score_graph(state).items():
        lines.append(fid + ": " + history)
    return lines


def _score_graph(state) -> dict[str, str]:
    graphs: dict[str, str] = {}
    series = state.score_history[-20:]
    if not series:
        return graphs
    max_score = max((max(entry["scores"].values(), default=1)
                     for entry in series), default=1) or 1
    for fid in state.turn_order:
        if fid not in state.factions or state.factions[fid].is_barbarian:
            continue
        cells = []
        for entry in series:
            value = entry["scores"].get(fid, 0)
            level = min(9, value * 10 // max_score)
            cells.append(str(level) if state.factions[fid].alive else "_")
        graphs[fid] = "".join(cells)
    return graphs


def draw_menu(stdscr, lines: list[str], mono: bool = False) -> None:
    try:
        height, width = stdscr.getmaxyx()
    except AttributeError:
        height, width = 40, 120
    stdscr.erase()
    for i, line in enumerate(lines[: height - 1]):
        _safe_addstr(stdscr, i, 0, line[: width - 1], 0)
    stdscr.refresh()


def draw_end(stdscr, state, mono: bool = False) -> None:
    draw_menu(stdscr, end_screen_lines(state), mono)


def draw_event(stdscr, state, mono: bool = False) -> None:
    event = state.pending_event or {}
    lines = [event.get("description", ""), ""]
    for i, choice in enumerate(event.get("choices", [])):
        lines.append(f"{i + 1}. {choice.get('label', '')}")
    lines.append("")
    lines.append("Press 1-9 to choose.")
    draw_menu(stdscr, [event.get("title", "Event")] + lines, mono)
