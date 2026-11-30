# DOMINION

A complete terminal 4X strategy game — explore, expand, exploit, and
exterminate — rendered with curses and built with the Python standard library.

Dominion is deliberately small enough to read in an afternoon and deep enough
to play for hundreds of turns: procedurally generated worlds, fog of war,
cities and economies, a technology DAG, tactical combat, diplomacy, random
events, barbarians, four victory paths, and AI opponents that plan from their
own fog-limited beliefs.

```
┌ DOMINION ───────────────────────────────────────────────────────────────┐
│ Aurelian Republic   Turn 42/300   Gold 184  Science +14  Culture +6     │
│ ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░ │
│      ~ ~ ~ ~ ~ ~ ~        ....TT....        ^^                          │
│   ~ ~ , , ~ ~ ~ ~       ..Alder*..TT..    ^^^^        o  barbarian      │
│  ~ ~ , , , ~ ~ ~        .TT....TT....     ^^^                          │
│ ... your cities, units, borders, resources and fog ...                  │
└─────────────────────────────────────────────────────────────────────────┘
```

## Requirements

- Python **3.11 or newer**
- A terminal of at least **100 columns × 30 rows**
- `curses` (bundled with CPython on Linux and macOS)
- `pytest` only for the test suite; the game itself uses no third-party packages

There is no installation step. Run it from this directory.

## Quick start

```bash
./run.sh                    # same as: python3 -m dominion
python3 -m dominion --seed 7 --map-size small --faction khorvash
```

The game opens directly on the map with your capital selected. Press `?` for
the in-game help, `n` to start a configured new game, and `q` to quit
(confirmation required).

Need a smaller terminal? `--force-small` starts anyway; the layout degrades
gracefully.

### Desktop icon (optional)

To launch DOMINION by double-clicking instead of typing a command, run this
once:

```bash
./tools/install_desktop_icon.sh
```

It creates `~/Desktop/DOMINION.desktop`, adds a **DOMINION** entry to your
application menu, and installs the game icon. The launcher automatically picks
an installed terminal emulator. Right-click the icon for a **Load Autosave**
action. If you move the project directory, run the installer again.

## Command-line options

| Option | Meaning |
|---|---|
| `--seed N` | Deterministic world seed; negative picks a random seed |
| `--map-size {tiny,small,medium,large}` | Map dimensions (default `medium`) |
| `--map-type {pangaea,continents,islands}` | World generation style |
| `--ais N` | Number of AI opponents, 0–7 |
| `--difficulty {easy,normal,hard,brutal}` | AI economy/combat tuning |
| `--faction ID` | Faction you control, or `random` |
| `--turns N` | Score-victory turn limit (default 300) |
| `--load PATH` | Load a save file or a bare save name |
| `--save PATH` | Save when the session ends |
| `--no-autosave` | Disable turn autosaves |
| `--simulate N` | Headless AI-only simulation; no terminal needed |
| `--json` | Machine-readable output for `--simulate`, `--check`, `--list-saves` |
| `--check` | Validate all content JSON and exit |
| `--list-saves` | List saves found in the XDG save directory |
| `--profile PATH` | Write cProfile statistics for the session |
| `--debug` | Verbose file logging |
| `--debug-ai` | Show AI belief/planning overlay |
| `--colorblind` | Add glyph borders alongside colour |
| `--mono` / `--no-color` | Force a monochrome UI |
| `--force-small` | Start below the recommended terminal size |
| `--no-verify-terminal` | Skip `TERM`/size preflight checks |

Examples:

```bash
./run.sh --seed 42 --map-size small --difficulty hard
./run.sh --load autosave
./run.sh --simulate 100 --map-size small --json
./run.sh --check
./run.sh --profile /tmp/dominion.prof
```

## How to play

Each turn you give orders to your units and cities, then end the turn. The AI
factions and barbarians act, the world advances, and control returns to you.

- **Explore** the map with military units and explorers. Fog hides terrain,
  units, cities, and resources until your units or borders reveal them.
- **Expand** by building settlers and founding cities at least three tiles
  apart. Cities claim territory, work tiles, and grow with food.
- **Exploit** by building improvements (farms, mines, roads), assigning worked
  tiles, constructing buildings, and researching technologies.
- **Exterminate** with military units. Combat uses strength, terrain, rivers,
  fortification, flanking, veterans, promotions, and ranged support. Taking a
  city can eliminate a civilization.

Victory paths:

| Victory | Condition |
|---|---|
| Domination | Control every other civilization's cities / eliminate them |
| Science | Complete the final technology chain and the Apollo project |
| Culture | Reach the culture target and build the required wonders |
| Score | Highest score when the turn limit is reached |

The final score combines population, cities, technologies, territory, wonders,
kills, and gold.

## Controls

Movement is cardinal only: **arrow keys** or **h j k l** move the cursor.
The letters `y`, `u`, `b`, and `n` are actions, not diagonals.

### Map

| Key | Action |
|---|---|
| Arrows / `h j k l` | Move cursor |
| `Enter` | Select tile, open city, or select unit |
| `Tab` | Cycle units that still need orders |
| `Space` | Next unit; if none need orders, end turn |
| `a` | Attack / open attack preview |
| `g` | Go-to cursor tile |
| `f` | Fortify |
| `s` | Sentry / wake |
| `H` | Heal in place |
| `p` | Pillage |
| `b` | Found city with a settler |
| `w` | Worker improvement menu |
| `u` | Upgrade unit |
| `r` | Choose promotion |
| `c` | City screen |
| `t` | Technology tree |
| `d` | Diplomacy |
| `m` | Full-screen minimap |
| `e` | End turn |
| `S` / `L` | Quicksave / quickload |
| `n` | New game configuration |
| `?` | Help |
| `q` | Quit (confirm) |

### Menus

- **City** — arrows move a tile cursor; `Enter` toggles a worked tile, `P`
  opens production, `B` rush-buys, `X` removes the first queue item, `[` and
  `]` reorder the queue, `A` re-enables automatic tile assignment, `Esc`
  returns.
- **Production** — `Up`/`Down`, `PgUp`/`PgDn`, `Enter` to add, `Esc` back.
- **Technology** — `Up`/`Down`, `PgUp`/`PgDn`, `Enter` to research, `Esc` back.
- **Diplomacy** — `Up`/`Down` select a civilization; `W` declare war, `P`
  peace, `O` open borders, `A` alliance, `T` offer gold for a technology,
  `X` denounce, `D` demand tribute, `Esc` back.
- **New game** — arrows change the selected field, `Enter` starts, `Esc`
  returns to the current game.
- **Events** — press `1`–`9` to choose; choices are binding.
- **End screen** — `Enter` starts a new game, `L` loads, `Q` quits.

Keybindings can be overridden in the settings file (see below).

## Files and saves

Dominion follows the XDG base-directory convention:

| Data | Location |
|---|---|
| Saves | `$XDG_DATA_HOME/dominion/saves/` (default `~/.local/share/dominion/saves/`) |
| Logs / crash reports | `$XDG_DATA_HOME/dominion/logs/` |
| Settings | `$XDG_CONFIG_HOME/dominion/settings.json` (default `~/.config/dominion/settings.json`) |

Autosaves run every 10 turns as `autosave.json`; `S` and `L` use
`quicksave.json`. Saves are atomic JSON writes (temp file + `fsync` +
`os.replace`), so an interrupted save never leaves a half-written file.
Older saves are migrated forward automatically through the version chain; a
future version is rejected with a clear error instead of being misread.

Settings are validated against a schema. Unknown keys and invalid types are
ignored with a log warning rather than crashing the game.

## Architecture

```
dominion/
  __main__.py          entry point for python -m dominion
  cli.py               arguments, logging, crash reports, headless simulation
  config.py            every balance constant and formula
  data/*.json          units, buildings, techs, events, wonders
  core/
    state.py           serializable GameState dataclass tree
    game.py            create_game, Game turn orchestration
    commands.py        the only mutation API used by UI and AI
    economy.py         city yields, production, upkeep, growth
    research.py        technology DAG and science
    combat.py          strength, previews, resolution, XP, promotions
    diplomacy.py       relations, war, peace, trade, alliances
    events_bus.py      typed in-process event bus
    random_events.py   event triggers and choices
    barbarians.py      camps, raiders, camp clearing
    vision.py          per-faction fog, memory, contact
    pathfinding.py     movement rules, A*, reachable tiles
    map_gen.py         procedural terrain, rivers, resources, starts
    turn.py            faction begin/end, round advancement
    save.py            atomic saves, migrations, settings
    content.py         JSON loading and schema validation
    hashing.py         canonical deterministic state hashing
    score.py, victory.py
  ai/
    beliefs.py         fog-limited BeliefMap (no hidden enemy state)
    planner.py         utility planner issuing commands only
    roles.py           strategic unit roles
    personalities.py   faction personality weights
    debug.py           overlay data
  ui/
    screen.py          curses application and input handling
    map_view.py        viewport, map drawing, minimap
    panels.py          top bar, side panel, log, popups
    menus.py           city, production, tech, diplomacy, help, end screens
    keymap.py          single source of truth for bindings/help
    colors.py          colour pairs, mono and colour-blind modes
tests/                 pytest suite
tools/balance.py       headless balance harness
BALANCE.md             generated balance report
```

Design rules enforced throughout:

- Core modules never import `curses`; the UI imports core, never the reverse.
- Every in-game mutation goes through a `Command` in `core/commands.py`.
- All randomness goes through `core/rng.py`; no game logic calls `random`.
- Balance lives in `config.py`; content lives in `data/*.json`.
- AI planning consumes only `BeliefMap` sightings plus its own state and
  terrain it has explored.

## Testing

```bash
python3 -m pytest -q
```

The suite covers content schema and DAG validation, map invariants,
determinism and golden hashes, save round-trips and migrations, command
validation, combat math, economy and production, AI belief filtering, vision,
headless simulations, CLI modes, and UI/keymap smoke paths that do not require
an interactive terminal.

## Balance tooling

```bash
python3 tools/balance.py                       # 3 seeds × 100 rounds, small map
python3 tools/balance.py --seeds 1,2,3 --turns 150 --map-size small
python3 tools/balance.py --json
python3 tools/balance.py --out BALANCE.md
```

The report shows average cities, units, technologies, gold, score, survival,
expansion curves, barbarian pressure, and combat volume. `BALANCE.md` in this
directory is a generated snapshot. Change one constant or content cost at a
time, rerun the same seeds, and compare.

## Accessibility and robustness

- Monochrome mode (`--mono`), colour-blind glyph borders (`--colorblind`), and
  a help screen generated from the live keymap.
- Crash reports include version, platform, traceback, and the active arguments,
  written to the XDG log directory.
- `SIGTERM` unwinds through `curses.wrapper` so the terminal is restored.
- The terminal preflight checks `TERM`, size, and TTY status before entering
  curses.
- Settings and saves are schema-validated; corrupt settings fall back to
  defaults, corrupt saves fail loudly.

## Extending

See [EXTENDING.md](EXTENDING.md) for adding units, buildings, technologies,
events, wonders, commands, AI behavior, balance knobs, UI screens, and save
migrations.
