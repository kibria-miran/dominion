"""Keymap: the single source of truth for bindings, help, and rebinding."""

from __future__ import annotations

import curses
from dataclasses import dataclass, field

ACTION_LABELS: dict[str, str] = {
    "select": "Select tile / unit / city",
    "cycle_idle": "Cycle units that need orders",
    "next_unit": "Next unit; end turn if none",
    "attack": "Attack / attack preview",
    "goto": "Go-to cursor tile",
    "fortify": "Fortify",
    "sentry": "Sentry / wake",
    "heal": "Heal in place",
    "pillage": "Pillage",
    "found_city": "Found city (settler)",
    "worker_menu": "Worker improvement menu",
    "upgrade": "Upgrade unit",
    "promotion": "Choose promotion",
    "city": "City screen",
    "tech": "Technology tree",
    "diplomacy": "Diplomacy",
    "minimap": "Full-screen minimap",
    "end_turn": "End turn",
    "save": "Quicksave",
    "load": "Quickload",
    "new_game": "New game configuration",
    "help": "Help",
    "quit": "Quit (confirm)",
    "cursor_up": "Cursor up",
    "cursor_down": "Cursor down",
    "cursor_left": "Cursor left",
    "cursor_right": "Cursor right",
}

DEFAULT_MAIN: dict[str, str] = {
    "ENTER": "select",
    "TAB": "cycle_idle",
    "SPACE": "next_unit",
    "a": "attack",
    "g": "goto",
    "f": "fortify",
    "s": "sentry",
    "H": "heal",
    "p": "pillage",
    "b": "found_city",
    "w": "worker_menu",
    "u": "upgrade",
    "r": "promotion",
    "c": "city",
    "t": "tech",
    "d": "diplomacy",
    "m": "minimap",
    "e": "end_turn",
    "S": "save",
    "L": "load",
    "n": "new_game",
    "?": "help",
    "q": "quit",
    "h": "cursor_left",
    "j": "cursor_down",
    "k": "cursor_up",
    "l": "cursor_right",
    "KEY_UP": "cursor_up",
    "KEY_DOWN": "cursor_down",
    "KEY_LEFT": "cursor_left",
    "KEY_RIGHT": "cursor_right",
}

DEFAULT_MENUS: dict[str, dict[str, str]] = {
    "city": {"KEY_UP": "cursor_up", "KEY_DOWN": "cursor_down",
             "KEY_LEFT": "cursor_left", "KEY_RIGHT": "cursor_right",
             "ENTER": "select", "P": "production", "B": "rush_buy",
             "X": "remove_queue", "[": "queue_left", "]": "queue_right",
             "A": "auto_tiles", "ESC": "back"},
    "production": {"KEY_UP": "cursor_up", "KEY_DOWN": "cursor_down",
                   "KEY_PPAGE": "page_up", "KEY_NPAGE": "page_down",
                   "ENTER": "select", "ESC": "back"},
    "tech": {"KEY_UP": "cursor_up", "KEY_DOWN": "cursor_down",
             "KEY_PPAGE": "page_up", "KEY_NPAGE": "page_down",
             "ENTER": "select", "ESC": "back"},
    "diplomacy": {"KEY_UP": "cursor_up", "KEY_DOWN": "cursor_down",
                  "W": "war", "P": "peace", "O": "open_borders",
                  "A": "alliance", "T": "trade_tech", "X": "denounce",
                  "D": "tribute", "ESC": "back"},
    "new_game": {"KEY_UP": "cursor_up", "KEY_DOWN": "cursor_down",
                 "KEY_LEFT": "cursor_left", "KEY_RIGHT": "cursor_right",
                 "ENTER": "select", "ESC": "back"},
    "help": {"ESC": "back"},
    "event": {"1": "choice_1", "2": "choice_2", "3": "choice_3",
              "4": "choice_4", "5": "choice_5", "6": "choice_6",
              "7": "choice_7", "8": "choice_8", "9": "choice_9"},
    "end": {"ENTER": "select", "L": "load", "Q": "quit"},
}

_KEY_NAMES = {
    10: "ENTER", 13: "ENTER", 9: "TAB", 32: "SPACE", 27: "ESC",
    curses.KEY_UP: "KEY_UP", curses.KEY_DOWN: "KEY_DOWN",
    curses.KEY_LEFT: "KEY_LEFT", curses.KEY_RIGHT: "KEY_RIGHT",
    curses.KEY_ENTER: "ENTER", curses.KEY_PPAGE: "KEY_PPAGE",
    curses.KEY_NPAGE: "KEY_NPAGE", curses.KEY_BACKSPACE: "BACKSPACE",
}


def key_name(key: int) -> str:
    if key in _KEY_NAMES:
        return _KEY_NAMES[key]
    try:
        return chr(key)
    except (ValueError, TypeError):
        return f"KEY_{key}"


@dataclass
class Keymap:
    modes: dict[str, dict[str, str]] = field(default_factory=dict)

    @classmethod
    def from_settings(cls, settings: dict | None = None) -> "Keymap":
        modes = {"map": dict(DEFAULT_MAIN)}
        for mode, bindings in DEFAULT_MENUS.items():
            modes[mode] = dict(bindings)
        keymap = cls(modes=modes)
        for action, key in ((settings or {}).get("keybindings") or {}).items():
            keymap.rebind(action, key)
        return keymap

    def rebind(self, action: str, key: str) -> None:
        if not isinstance(key, str) or len(key) != 1:
            return
        for mode_name, bindings in self.modes.items():
            for existing, act in list(bindings.items()):
                if act == action:
                    del bindings[existing]
            bindings[key] = action

    def action(self, mode: str, key: int) -> str | None:
        name = key_name(key)
        return self.modes.get(mode, {}).get(name)

    def bindings_for(self, mode: str) -> dict[str, str]:
        return dict(self.modes.get(mode, {}))
