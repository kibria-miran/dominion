"""UI smoke tests that do not require an interactive terminal."""

from __future__ import annotations

import curses

from dominion.core.game import Game, create_game
from dominion.ui.colors import colorblind_border, terrain_attr, ui_attr
from dominion.ui.keymap import ACTION_LABELS, DEFAULT_MAIN, Keymap, key_name
from dominion.ui import menus
from dominion.ui.map_view import Viewport, minimap
from dominion.ui.screen import DominionUI


class FakeScreen:
    def __init__(self, height=40, width=120):
        self.height = height
        self.width = width
        self.writes = []

    def getmaxyx(self):
        return self.height, self.width

    def addstr(self, y, x, text, attr=0):
        self.writes.append((y, x, text, attr))

    def erase(self):
        pass

    def bkgd(self, *args, **kwargs):
        pass

    def refresh(self):
        pass

    def keypad(self, flag):
        pass

    def timeout(self, ms):
        pass

    def nodelay(self, flag):
        pass


def _ui():
    state = create_game(seed=303, map_size="tiny", num_ais=2,
                        human_faction="aurelia", max_turns=30)
    game = Game(state, autosave=False)
    ui = DominionUI(state, game, settings={"color_mode": "mono"})
    ui.stdscr = FakeScreen()
    return ui


def test_keymap_covers_every_action_label():
    for action in DEFAULT_MAIN.values():
        assert action in ACTION_LABELS


def test_keymap_rebinding_replaces_action():
    km = Keymap.from_settings({"keybindings": {"attack": "z"}})
    assert km.action("map", ord("z")) == "attack"
    assert km.action("map", ord("a")) is None


def test_key_names_for_special_keys():
    assert key_name(curses.KEY_UP) == "KEY_UP"
    assert key_name(10) == "ENTER"
    assert key_name(ord("x")) == "x"


def test_ui_navigation_modes_and_quit_confirmation():
    ui = _ui()
    assert ui.human == "aurelia"
    assert ui.selected_unit_id is not None
    ui._handle_key(ord("t"))
    assert ui.mode == "tech"
    ui._handle_key(27)  # ESC
    assert ui.mode == "map"
    ui._handle_key(ord("?"))
    assert ui.mode == "help"
    ui._handle_key(27)
    assert ui.mode == "map"
    ui._handle_key(ord("q"))
    assert ui.quit_confirm is True
    ui._handle_key(27)
    assert ui.quit_confirm is False
    ui._handle_key(ord("q"))
    assert ui._handle_key(10) == "quit"


def test_minimap_dimensions_and_characters():
    state = create_game(seed=404, map_size="tiny", num_ais=1,
                        human_faction="aurelia", max_turns=20)
    rows = minimap(state, "aurelia", width=18, height=7)
    assert len(rows) == 7
    assert all(len(row) == 18 for row in rows)
    assert any(ch != " " for row in rows for ch in row)


def test_viewport_keeps_cursor_in_view():
    vp = Viewport(width=20, height=10)
    vp.scroll_to(40, 40)
    assert vp.x <= 40 < vp.x + vp.width
    assert vp.y <= 40 < vp.y + vp.height
    vp.scroll_to(0, 0)
    assert vp.x == 0 and vp.y == 0


def test_end_screen_and_event_screen_draw():
    ui = _ui()
    state = ui.state
    state.game_over = True
    state.winner = "aurelia"
    state.victory_type = "score"
    lines = menus.end_screen_lines(state)
    assert any("VICTORY" in line for line in lines)
    menus.draw_end(ui.stdscr, state, mono=True)
    state.pending_event = {
        "faction_id": "aurelia",
        "title": "Test Event",
        "description": "A test event occurs.",
        "choices": [{"label": "Choose A", "effects": {"gold": 1}},
                    {"label": "Choose B", "effects": {"culture": 1}}],
    }
    menus.draw_event(ui.stdscr, state, mono=True)
    assert ui.stdscr.writes


def test_color_helpers_do_not_raise_without_curses_init():
    for terrain in ("plains", "deep_ocean", "mountains", "not_a_terrain"):
        terrain_attr(terrain, mono=True)
    for which in ("cursor", "title", "good", "bad", "unknown"):
        ui_attr(which, mono=True)
    assert colorblind_border("aurelia")
