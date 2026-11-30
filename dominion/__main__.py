"""Entry point for ``python -m dominion``."""

from __future__ import annotations

import signal
import sys


def _restore_terminal_and_exit(signum, frame):  # pragma: no cover
    try:
        import curses
        curses.endwin()
    except Exception:
        pass
    raise SystemExit(130 if signum == signal.SIGINT else 143)


def main() -> int:
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _restore_terminal_and_exit)
        except (ValueError, OSError):  # pragma: no cover
            pass
    from dominion.cli import main
    return main(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
