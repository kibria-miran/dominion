"""Arguments, logging, crash reports, headless simulation, and launch."""

from __future__ import annotations

import argparse
import json
import logging
import logging.handlers
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

from dominion import config
from dominion.core.content import content_counts, load_content
from dominion.core.game import Game, GameState, create_game
from dominion.core.save import autosave_path, list_saves, load_game, \
    quicksave_path, save_game

_LOGGER: logging.Logger | None = None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dominion",
        description=f"{config.GAME_NAME} - terminal 4X strategy game")
    parser.add_argument("--version", action="version",
                        version=f"{config.GAME_NAME} {config.VERSION}")
    parser.add_argument("--seed", type=int, default=42,
                        help="deterministic world seed; negative picks random")
    parser.add_argument("--map-size", choices=tuple(config.MAP_SIZES),
                        default="medium")
    parser.add_argument("--map-type", choices=config.MAP_TYPES,
                        default="pangaea")
    parser.add_argument("--ais", type=int, default=3,
                        help="number of AI opponents, 0-7")
    parser.add_argument("--difficulty", choices=config.DIFFICULTIES,
                        default="normal")
    parser.add_argument("--faction", default="random",
                        help="faction id to control, or 'random'")
    parser.add_argument("--turns", type=int,
                        default=config.DEFAULT_TURN_LIMIT,
                        help="score-victory turn limit")
    parser.add_argument("--load", metavar="PATH",
                        help="load a save file or bare save name")
    parser.add_argument("--save", metavar="PATH",
                        help="save when the session ends")
    parser.add_argument("--no-autosave", action="store_true")
    parser.add_argument("--simulate", nargs="?", const=50, type=int,
                        metavar="N", help="headless AI-only simulation")
    parser.add_argument("--check", action="store_true",
                        help="validate all content JSON and exit")
    parser.add_argument("--list-saves", action="store_true")
    parser.add_argument("--json", action="store_true",
                        help="machine-readable output")
    parser.add_argument("--profile", metavar="PATH",
                        help="write cProfile statistics")
    parser.add_argument("--debug", action="store_true", help="verbose logging")
    parser.add_argument("--debug-ai", action="store_true",
                        help="AI belief/planning overlay")
    parser.add_argument("--mono", "--no-color", dest="mono",
                        action="store_true", help="force monochrome UI")
    parser.add_argument("--colorblind", action="store_true")
    parser.add_argument("--force-small", action="store_true",
                        help="start below the recommended terminal size")
    parser.add_argument("--no-verify-terminal", action="store_true")
    return parser


def _setup_logging(debug: bool) -> logging.Logger:
    global _LOGGER
    if _LOGGER is not None:
        return _LOGGER
    logger = logging.getLogger("dominion")
    logger.setLevel(logging.DEBUG if debug else logging.INFO)
    try:
        log_dir = config.get_logs_dir()
        log_dir.mkdir(parents=True, exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(
            log_dir / "dominion.log", maxBytes=1_000_000, backupCount=3)
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    except OSError:
        pass
    _LOGGER = logger
    return logger


def write_crash_report(exc: BaseException, context: dict | None = None) -> Path:
    """Write a crash log under the XDG log dir and return its path."""
    log_dir = config.get_logs_dir()
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        path = log_dir / f"crash-{datetime.now().strftime('%Y%m%d-%H%M%S')}.log"
        lines = [
            f"Dominion {config.VERSION} crash report",
            f"time: {datetime.now().isoformat()}",
            f"platform: {sys.platform}",
            "",
            "context:",
            json.dumps(context or {}, indent=2, default=repr),
            "",
            "traceback:",
            "".join(traceback.format_exception(exc)),
        ]
        path.write_text("\n".join(lines), encoding="utf-8")
    except OSError:
        path = Path("crash-report-failed.log")
    return path


def _resolve_save(name: str) -> Path:
    """Resolve a save argument: existing path first, then XDG saves dir."""
    candidate = Path(name)
    if candidate.exists():
        return candidate
    if candidate.suffix != ".json":
        xdg = config.get_saves_dir() / f"{candidate.name}.json"
        if xdg.exists():
            return xdg
    xdg_bare = config.get_saves_dir() / candidate.name
    if xdg_bare.exists():
        return xdg_bare
    return candidate


def _sim_report(state: GameState, rounds: int) -> dict:
    from dominion.core.score import scoreboard
    rows = scoreboard(state)
    return {
        "seed": state.seed,
        "rounds": rounds,
        "turn": state.turn,
        "game_over": state.game_over,
        "winner": state.winner,
        "victory_type": state.victory_type,
        "cities": len(state.cities),
        "units": len(state.units),
        "factions": {fid: {
            "cities": len(state.faction_cities(fid)),
            "units": len(state.faction_units(fid)),
            "techs": len(state.factions[fid].techs),
            "gold": round(state.factions[fid].gold, 1),
            "alive": state.factions[fid].alive,
        } for fid in state.turn_order if fid in state.factions},
        "scoreboard": rows,
    }


def _run_simulation(args, state: GameState, rounds: int) -> int:
    game = Game(state, autosave=not args.no_autosave)
    executed = 0
    for _ in range(rounds):
        if state.game_over:
            break
        game.run_round()
        executed += 1
    report = _sim_report(state, executed)
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        winner = report["winner"] or "no winner yet"
        print(f"{config.GAME_NAME}: seed {state.seed}, {executed} rounds, "
              f"turn {state.turn}, winner: {winner}")
        for row in report["scoreboard"]:
            print(f"  {row['name']}: score {row['score']}"
                  f"{'' if row['alive'] else ' (eliminated)'}")
    if args.save:
        save_game(state, _resolve_save(args.save))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _setup_logging(args.debug)

    if args.check:
        content = load_content()
        counts = content_counts(content)
        if args.json:
            print(json.dumps(counts, indent=2, sort_keys=True))
        else:
            print(f"{config.GAME_NAME}: content OK - " + ", ".join(
                f"{key}: {value}" for key, value in sorted(counts.items())))
        return 0

    if args.list_saves:
        rows = list_saves()
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            if not rows:
                print("no saves found")
            for row in rows:
                print(f"{row['name']}  (turn {row.get('turn')})")
        return 0

    state: GameState | None = None
    if args.load:
        try:
            state = load_game(_resolve_save(args.load))
        except Exception as exc:
            print(f"dominion: failed to load '{args.load}': {exc}",
                  file=sys.stderr)
            return 1
    else:
        try:
            state = create_game(
                seed=args.seed if args.seed >= 0 else int(time.time()),
                map_size=args.map_size, map_type=args.map_type,
                num_ais=max(0, min(7, args.ais)),
                difficulty=args.difficulty,
                human_faction=None if args.simulate is not None
                else args.faction,
                max_turns=args.turns)
        except ValueError as exc:
            print(f"dominion: {exc}", file=sys.stderr)
            return 1

    if args.simulate is not None:
        try:
            return _run_simulation(args, state, max(1, args.simulate))
        except Exception as exc:  # pragma: no cover - safety net
            write_crash_report(exc, {"seed": state.seed,
                                     "mode": "simulate",
                                     "argv": sys.argv[1:]})
            print(f"dominion: simulation crashed: {exc}", file=sys.stderr)
            return 1

    return _run_interactive(args, state)


def _run_interactive(args, state: GameState) -> int:
    from dominion.core.save import load_settings
    settings = load_settings()
    if args.mono:
        settings["color_mode"] = "mono"
    if args.colorblind:
        settings["color_mode"] = "colorblind"

    if not args.no_verify_terminal:
        error = _terminal_preflight(force_small=args.force_small)
        if error:
            print(f"dominion: {error}", file=sys.stderr)
            return 1

    import curses

    from dominion.ui.screen import DominionUI

    game = Game(state, autosave=not args.no_autosave, settings=settings)

    def _curses_main(stdscr) -> None:
        ui = DominionUI(state, game, settings=settings, stdscr=stdscr,
                        debug_ai=args.debug_ai)
        ui.run()

    try:
        result = curses.wrapper(_curses_main)
    except KeyboardInterrupt:
        result = None
    except Exception as exc:  # pragma: no cover - crash safety net
        write_crash_report(exc, {"seed": state.seed, "turn": state.turn,
                                 "argv": sys.argv[1:]})
        print(f"dominion: crashed (a report was written): {exc}",
              file=sys.stderr)
        return 1
    _ = result
    if args.save:
        save_game(state, _resolve_save(args.save))
    return 0


def _terminal_preflight(force_small: bool = False) -> str | None:
    import os
    import sys as _sys

    term = os.environ.get("TERM")
    if not term or term == "dumb":
        return "no usable terminal ($TERM is unset or 'dumb')"
    if not _sys.stdin.isatty() or not _sys.stdout.isatty():
        return "stdin/stdout is not a TTY; use --simulate for headless play"
    if force_small:
        return None
    try:
        import curses
        stdscr = curses.initscr()
        rows, cols = stdscr.getmaxyx()
        curses.endwin()
    except Exception:
        return None
    if cols < config.MIN_TERM_COLS or rows < config.MIN_TERM_ROWS:
        return (f"terminal too small ({cols}x{rows}); "
                f"{config.MIN_TERM_COLS}x{config.MIN_TERM_ROWS} recommended, "
                "use --force-small to override")
    return None


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
