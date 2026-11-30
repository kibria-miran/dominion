"""The curses application and input handling."""

from __future__ import annotations

from typing import Optional

from dominion import config
from dominion.core.commands import CommandError, execute_command
from dominion.core.game import Game, GameState
from dominion.ui import menus, panels
from dominion.ui.keymap import Keymap
from dominion.ui.map_view import Viewport, draw_map, minimap


class DominionUI:
    def __init__(self, state: GameState, game: Game, settings: dict | None = None,
                 stdscr=None, debug_ai: bool = False) -> None:
        self.state = state
        self.game = game
        self.settings = settings or {}
        self.stdscr = stdscr
        self.debug_ai = debug_ai
        self.human = state.human_faction_id or ""
        self.keymap = Keymap.from_settings(self.settings)
        self.mode = "map"
        self.cursor = self._initial_cursor()
        self.selected_unit_id: Optional[int] = self._initial_selection()
        self.quit_confirm = False
        self.message = ""
        self.menu_index = 0
        self.vp = Viewport(width=70, height=20,
                           map_width=state.terrain.width,
                           map_height=state.terrain.height)
        self.vp.scroll_to(*self.cursor)
        self.colorblind = self.settings.get("color_mode") == "colorblind"
        self.mono = self.settings.get("color_mode") in ("mono",)

    # ------------------------------------------------------------- helpers --
    def _initial_cursor(self):
        city = self.state.faction_cities(self.human)
        if city:
            return (city[0].x, city[0].y)
        return (0, 0)

    def _initial_selection(self) -> Optional[int]:
        units = self.state.faction_units(self.human)
        return units[0].id if units else None

    def needs_orders(self) -> list:
        return [u for u in self.state.faction_units(self.human)
                if u.mp > 0 and not u.sentry and not u.worker_task]

    def run(self) -> None:
        import curses
        stdscr = self.stdscr
        stdscr.keypad(True)
        stdscr.timeout(100)
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        running = True
        while running:
            self.draw()
            key = stdscr.getch()
            if key == -1:
                continue
            if key == curses.KEY_RESIZE:
                continue
            result = self._handle_key(key)
            if result == "quit":
                running = False

    # ---------------------------------------------------------------- input --
    def _handle_key(self, key: int):
        """Handle one key; returns 'quit' when the app should exit."""
        if self.quit_confirm:
            if key == 27:  # ESC
                self.quit_confirm = False
                return None
            if key in (10, 13):
                return "quit"
            return None

        action = self.keymap.action(self.mode, key)

        if key == 27 and self.mode != "map":
            self.mode = "map"
            return None

        handler = getattr(self, f"_handle_{self.mode}", None)
        if handler is not None:
            handled = handler(action, key)
            if handled is not None:
                return handled
        return None

    def _handle_map(self, action, key):
        from dominion.core.commands import (AssignTile, Attack, BuyProduction,
                                            Fortify, FoundCity, HealUnit,
                                            MoveUnit, Pillage, Sentry,
                                            SetGoto, SetProduction,
                                            SetResearch, WakeUnit)
        state = self.state
        if action == "cursor_up":
            self._move_cursor(0, -1)
        elif action == "cursor_down":
            self._move_cursor(0, 1)
        elif action == "cursor_left":
            self._move_cursor(-1, 0)
        elif action == "cursor_right":
            self._move_cursor(1, 0)
        elif action == "select":
            self._select_at_cursor()
        elif action == "cycle_idle":
            self._cycle_idle()
        elif action == "next_unit":
            if not self._cycle_idle():
                self._end_turn_safe()
        elif action == "end_turn":
            self._end_turn_safe()
        elif action == "attack":
            self._try_attack()
        elif action == "goto":
            self._try_goto()
        elif action == "fortify":
            self._unit_command(Fortify)
        elif action == "sentry":
            self._unit_command_toggle_sentry()
        elif action == "heal":
            self._unit_command(HealUnit)
        elif action == "pillage":
            self._unit_command(Pillage)
        elif action == "found_city":
            self._unit_command(FoundCity)
        elif action == "worker_menu":
            self._worker_menu()
        elif action == "upgrade":
            from dominion.core.commands import UpgradeUnit
            self._unit_command(UpgradeUnit)
        elif action == "promotion":
            self._choose_promotion()
        elif action == "city":
            self._open_city_screen()
        elif action == "tech":
            self.mode = "tech"
            self.menu_index = 0
        elif action == "diplomacy":
            self.mode = "diplomacy"
            self.menu_index = 0
        elif action == "minimap":
            self.mode = "minimap"
        elif action == "save":
            self._quicksave()
        elif action == "load":
            self._quickload()
        elif action == "new_game":
            self.mode = "new_game"
        elif action == "help":
            self.mode = "help"
        elif action == "quit":
            self.quit_confirm = True
        _ = (AssignTile, Attack, BuyProduction, MoveUnit, SetGoto,
             SetProduction, SetResearch, WakeUnit)
        return None

    def _handle_tech(self, action, key):
        lines = menus.tech_tree_lines(self.state, self.human)
        if action == "cursor_up":
            self.menu_index = max(0, self.menu_index - 1)
        elif action == "cursor_down":
            self.menu_index = min(len(lines) - 1, self.menu_index + 1)
        elif action == "select":
            self._research_selected()
        return None

    def _handle_diplomacy(self, action, key):
        others = [f.id for f in self.state.factions.values()
                  if f.id != self.human and not f.is_barbarian]
        if action == "cursor_up":
            self.menu_index = max(0, self.menu_index - 1)
        elif action == "cursor_down":
            self.menu_index = min(max(0, len(others) - 1), self.menu_index + 1)
        elif action in ("war", "peace", "open_borders", "alliance",
                        "trade_tech", "denounce", "tribute"):
            self._diplomacy_action(action, others)
        return None

    def _handle_help(self, action, key):
        if action == "back" or key == 27:
            self.mode = "map"
        return None

    def _handle_minimap(self, action, key):
        if key == 27 or action in ("back", "minimap", "select"):
            self.mode = "map"
        return None

    def _handle_city(self, action, key):
        if action == "back" or key == 27:
            self.mode = "map"
        return None

    def _handle_new_game(self, action, key):
        if action == "back" or key == 27:
            self.mode = "map"
        return None

    def _handle_end(self, action, key):
        if action == "quit":
            return "quit"
        return None

    # -------------------------------------------------------------- actions --
    def _move_cursor(self, dx: int, dy: int) -> None:
        x = max(0, min(self.state.terrain.width - 1, self.cursor[0] + dx))
        y = max(0, min(self.state.terrain.height - 1, self.cursor[1] + dy))
        self.cursor = (x, y)
        self.vp.scroll_to(x, y)

    def _select_at_cursor(self) -> None:
        x, y = self.cursor
        units = [u for u in self.state.units_at(x, y)
                 if u.faction_id == self.human]
        if units:
            self.selected_unit_id = units[0].id
            self.message = ""
            return
        city = self.state.city_at(x, y)
        if city is not None and city.faction_id == self.human:
            self.selected_city_id = city.id
            self.mode = "city"

    def _cycle_idle(self) -> bool:
        idle = self.needs_orders()
        if not idle:
            return False
        ids = [u.id for u in idle]
        if self.selected_unit_id in ids:
            index = ids.index(self.selected_unit_id)
            self.selected_unit_id = ids[(index + 1) % len(ids)]
        else:
            self.selected_unit_id = ids[0]
        unit = self.state.units.get(self.selected_unit_id)
        if unit is not None:
            self.cursor = (unit.x, unit.y)
            self.vp.scroll_to(*self.cursor)
        return True

    def _end_turn_safe(self) -> None:
        if self.state.pending_event:
            from dominion.core.random_events import resolve_pending_event
            resolve_pending_event(self.state, 0)
        try:
            self.game.end_turn()
            self.message = ""
        except CommandError as exc:
            self.message = str(exc)

    def _try_attack(self) -> None:
        from dominion.core.commands import Attack
        unit = self.state.units.get(self.selected_unit_id)
        if unit is None:
            self.message = "no unit selected"
            return
        try:
            result = self.game.execute(Attack(faction_id=self.human,
                                              attacker_id=unit.id,
                                              target_x=self.cursor[0],
                                              target_y=self.cursor[1]))
            self.message = f"attack resolved: {result}"
        except CommandError as exc:
            self.message = str(exc)

    def _try_goto(self) -> None:
        from dominion.core.commands import MoveUnit, SetGoto
        unit = self.state.units.get(self.selected_unit_id)
        if unit is None:
            self.message = "no unit selected"
            return
        try:
            self.game.execute(SetGoto(faction_id=self.human,
                                      unit_id=unit.id,
                                      x=self.cursor[0], y=self.cursor[1]))
            self.game.execute(MoveUnit(faction_id=self.human,
                                       unit_id=unit.id,
                                       x=self.cursor[0], y=self.cursor[1]))
        except CommandError as exc:
            self.message = str(exc)

    def _unit_command(self, cls) -> None:
        unit = self.state.units.get(self.selected_unit_id)
        if unit is None:
            self.message = "no unit selected"
            return
        try:
            kwargs = {"faction_id": self.human, "unit_id": unit.id}
            self.game.execute(cls(**kwargs))
            self.message = ""
        except CommandError as exc:
            self.message = str(exc)

    def _unit_command_toggle_sentry(self) -> None:
        from dominion.core.commands import Sentry, WakeUnit
        unit = self.state.units.get(self.selected_unit_id)
        if unit is None:
            return
        cls = WakeUnit if unit.sentry else Sentry
        self._unit_command(cls)

    def _worker_menu(self) -> None:
        from dominion.core.commands import ImproveTile
        unit = self.state.units.get(self.selected_unit_id)
        if unit is None:
            return
        for imp_id in config.IMPROVEMENTS:
            try:
                self.game.execute(ImproveTile(faction_id=self.human,
                                              unit_id=unit.id,
                                              improvement=imp_id))
                return
            except CommandError:
                continue

    def _choose_promotion(self) -> None:
        from dominion.core.commands import ChoosePromotion
        unit = self.state.units.get(self.selected_unit_id)
        if unit is None or not unit.promotion_choices:
            self.message = "no promotion available"
            return
        try:
            self.game.execute(ChoosePromotion(faction_id=self.human,
                                              unit_id=unit.id,
                                              promotion=unit.promotion_choices[0]))
        except CommandError as exc:
            self.message = str(exc)

    def _open_city_screen(self) -> None:
        x, y = self.cursor
        city = self.state.city_at(x, y)
        if city is None:
            own = self.state.faction_cities(self.human)
            city = own[0] if own else None
        if city is None:
            return
        self.selected_city_id = city.id
        self.mode = "city"

    def _research_selected(self) -> None:
        from dominion.core.commands import SetResearch
        from dominion.core.research import available_techs
        available = available_techs(self.state, self.state.factions[self.human])
        if self.menu_index < len(available):
            try:
                self.game.execute(SetResearch(faction_id=self.human,
                                              tech_id=available[self.menu_index]))
                self.mode = "map"
            except CommandError as exc:
                self.message = str(exc)

    def _diplomacy_action(self, action: str, others: list[str]) -> None:
        from dominion.core.commands import (DeclareWar, DemandTribute, Denounce,
                                            ProposePeace, ProposeTreaty,
                                            TradeTech)
        if self.menu_index >= len(others):
            return
        target = others[self.menu_index]
        table = {
            "war": lambda: DeclareWar(faction_id=self.human, target=target),
            "peace": lambda: ProposePeace(faction_id=self.human, target=target),
            "open_borders": lambda: ProposeTreaty(faction_id=self.human,
                                                  target=target,
                                                  kind="open_borders"),
            "alliance": lambda: ProposeTreaty(faction_id=self.human,
                                              target=target, kind="alliance"),
            "denounce": lambda: Denounce(faction_id=self.human, target=target),
            "tribute": lambda: DemandTribute(faction_id=self.human,
                                             target=target, amount=30),
        }
        if action == "trade_tech":
            known = [t for t in self.state.factions[target].techs
                     if t not in self.state.factions[self.human].techs]
            if not known:
                self.message = "nothing to trade"
                return
            command = TradeTech(faction_id=self.human, target=target,
                                tech_id=known[0])
        else:
            command = table[action]()
        try:
            result = self.game.execute(command)
            self.message = str(result)
        except CommandError as exc:
            self.message = str(exc)

    def _quicksave(self) -> None:
        from dominion.core.save import quicksave_path, save_game
        try:
            save_game(self.state, quicksave_path())
            self.message = "saved"
        except OSError as exc:
            self.message = f"save failed: {exc}"

    def _quickload(self) -> None:
        from dominion.core.save import load_game, quicksave_path
        try:
            loaded = load_game(quicksave_path())
            self.state.__dict__.update(loaded.__dict__)
            self.message = "loaded"
        except Exception as exc:
            self.message = f"load failed: {exc}"

    # ---------------------------------------------------------------- draw --
    def draw(self) -> None:
        stdscr = self.stdscr
        if stdscr is None:
            return
        try:
            height, width = stdscr.getmaxyx()
        except AttributeError:
            height, width = 40, 120
        if self.mode == "map":
            stdscr.erase()
            draw_map(stdscr, self.state, self.human, self.vp, self.cursor,
                     mono=self.mono, colorblind=self.colorblind)
            panels.draw_panels(stdscr, self.state, self.human, self.cursor,
                               self.vp, height, width, mono=self.mono)
            if self.message:
                panels.draw_popup(stdscr, "Message", [self.message],
                                  height, width, mono=self.mono)
            if self.state.pending_event and \
                    self.state.pending_event.get("faction_id") == self.human:
                menus.draw_event(stdscr, self.state, mono=self.mono)
            stdscr.refresh()
        elif self.mode in ("tech", "diplomacy", "help", "city", "new_game",
                           "minimap", "end"):
            if self.mode == "tech":
                lines = menus.tech_tree_lines(self.state, self.human,
                                              self.menu_index)
            elif self.mode == "diplomacy":
                lines = menus.diplomacy_lines(self.state, self.human,
                                              self.menu_index)
            elif self.mode == "help":
                lines = menus.help_lines(self.keymap)
            elif self.mode == "city":
                city = getattr(self, "selected_city_id", None)
                city_obj = self.state.cities.get(city)
                lines = menus.city_screen_lines(self.state, city_obj) \
                    if city_obj else ["no city"]
            elif self.mode == "minimap":
                lines = minimap(self.state, self.human, width=40, height=15)
            else:
                lines = ["New game: restart the process with new flags", ""]
                lines += menus.help_lines(self.keymap)[:10]
            menus.draw_menu(stdscr, lines, mono=self.mono)
            if self.mode == "end":
                menus.draw_end(stdscr, self.state, mono=self.mono)
        if self.state.game_over:
            menus.draw_end(stdscr, self.state, mono=self.mono)
