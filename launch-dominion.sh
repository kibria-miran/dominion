#!/usr/bin/env bash
# Launch DOMINION from a desktop icon or file manager.
# The game runs in the current terminal; this wrapper only fixes the working
# directory so `python3 -m dominion` can always find the package.
set -u

ROOT="$(cd -- "$(dirname -- "$(readlink -f -- "$0")")" && pwd)"
cd "$ROOT"

./run.sh "$@"
status=$?

# Keep the window open long enough to read startup errors. A normal quit
# closes the terminal immediately.
if [ "$status" -ne 0 ]; then
    printf '\nDOMINION exited with status %s.\nPress Enter to close this window...' "$status"
    read -r _ || true
fi

exit "$status"
