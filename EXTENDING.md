# Extending Dominion

Dominion is organized around a few hard boundaries. Respecting them keeps the
game deterministic, testable, and safe to modify.

1. **Content is data.** Units, buildings, technologies, events, and wonders live
   in `dominion/data/*.json` and are validated by `core/content.py`.
2. **Core never imports curses.** `dominion/core` and `dominion/ai` must remain
   UI-agnostic. The UI depends on core, not the reverse.
3. **Mutations are commands.** Player and AI actions construct `Command`
   objects from `core/commands.py`; only `execute_command` applies them.
4. **Randomness is injected.** Use `state.rng` (a `GameRNG`). Never import
   Python's `random` in game logic.
5. **Balance is central.** Numeric tuning belongs in `dominion/config.py`;
   content costs/effects belong in JSON.
6. **AI sees beliefs, not truth.** The planner may read its own units/cities,
   terrain it has explored, and `BeliefMap`; never hidden enemy state.

After a change, run:

```bash
python3 -m compileall -q dominion
python3 -m pytest -q
python3 -m dominion --check
```

## Adding a unit

Append an object to `dominion/data/units.json`:

```json
{
  "id": "longbowman",
  "name": "Longbowman",
  "glyph": "L",
  "unit_class": "ranged",
  "domain": "land",
  "attack": 14,
  "defense": 8,
  "max_hp": 90,
  "move": 2,
  "vision": 2,
  "range": 2,
  "cost": 70,
  "upkeep": 1,
  "resource": null,
  "tech": "archery",
  "upgrade_to": null,
  "abilities": []
}
```

Required fields and constraints:

- `unit_class`: `melee`, `ranged`, `cavalry`, `siege`, `naval`, `civilian`,
  or `explorer`.
- `domain`: `land`, `sea`, or `air`.
- `attack`, `defense`, `max_hp`, `move`, `vision`, `range`, `cost`, `upkeep`
  are non-negative integers; `max_hp > 0`.
- `tech`, `resource`, and `upgrade_to` may be `null`; if set they must resolve.
- `abilities` is a list. The engine currently interprets `found_city` and
  `improve` (worker).

Then make it reachable by listing its id in a technology's `unlocks.units`, or
leave it unlocked from the start by omitting `tech`.

## Adding a building

Append to `dominion/data/buildings.json`:

```json
{
  "id": "aqueduct",
  "name": "Aqueduct",
  "cost": 90,
  "upkeep": 1,
  "tech": "engineering",
  "effects": {"food": 2, "happiness": 1}
}
```

`cost > 0`, `upkeep >= 0`, and `effects` must be an object. Effects are summed
per city. Supported yield keys are `food`, `prod`, `gold`, `science`, and
`culture`; other recognized keys include `happiness`, `growth`,
`city_defense`, `hp`, and `science_win` (wonders).

Buildings are per-city: a city may not build the same building twice, but other
cities of the same faction can.

## Adding a technology

Append to `dominion/data/techs.json`:

```json
{
  "id": "engineering",
  "name": "Engineering",
  "era": 2,
  "cost": 70,
  "prereqs": ["masonry"],
  "unlocks": {
    "buildings": ["aqueduct"],
    "improvements": [],
    "units": [],
    "wonders": []
  },
  "modifiers": {"prod_bonus": 0.05}
}
```

Rules enforced by the loader:

- Unique `id`; `1 <= era <= 5`; `cost > 0`.
- Prerequisite ids must exist, and the graph must be acyclic.
- Every id in `unlocks` must exist in the corresponding content file.
- At least one unlock or modifier is required.

Modifier keys are read as faction-wide bonuses. Yield modifiers use
`<yield>_bonus` (`food_bonus`, `prod_bonus`, `gold_bonus`, `science_bonus`,
`culture_bonus`); `production_bonus` is accepted as an alias for `prod_bonus`.
Combat modifiers are `combat_bonus`, `attack_bonus`, `defense_bonus`,
`city_defense`, and `vision_bonus`. Growth uses `growth_bonus` and movement
uses `movement_bonus`.

## Adding an event

Append to `dominion/data/events.json`:

```json
{
  "id": "river_flood",
  "title": "River Flood",
  "description": "Spring rains swell the river past its banks.",
  "min_era": 1,
  "choices": [
    {"label": "Rebuild the levees (-20 Gold, +1 Happiness)", "effects": {"gold": -20, "happiness": 1}},
    {"label": "Move the market (+25 Gold)", "effects": {"gold": 25}}
  ]
}
```

`min_era` gates when the event can fire. Each choice needs a label and effects
object. Supported effect keys:

| Key | Result |
|---|---|
| `gold`, `culture`, `science`, `food`, `prod` | Immediate change |
| `happiness`, `population` | Applied to the faction's first city |
| `unit_xp` | XP to every unit |
| `unit` | Spawn a unit type in the first city |
| `tech` | Grant a technology if era/prerequisites allow |
| `diplomacy` | Shift all met relations |

Numeric clamping and prereq checks happen in `core/random_events.py`.

## Adding a wonder

Append to `dominion/data/wonders.json`:

```json
{
  "id": "grand_canal",
  "name": "Grand Canal",
  "cost": 300,
  "tech": "engineering",
  "effects": {"gold": 6, "culture": 3, "happiness": 1}
}
```

Only one civilization can complete a given wonder. If another faction finishes
it first, competing queues fail and receive the consolation configured by
`WONDER_FAIL_GOLD_FRAC`. Wonders cannot be rush-bought.

## Adding a command

Commands are the mutation contract. To add one:

1. Define a dataclass in `dominion/core/commands.py` deriving from `Command`.
2. Implement `apply(self, state)`. Validate first and raise `CommandError`
   **before** mutating anything.
3. Keep the command JSON-serialisable (plain dataclass fields).
4. If the command can change what a faction sees, add its class name to
   `VISION_COMMANDS`.
5. Call it from the UI or AI through `execute_command` / `Game.execute`.
6. Add tests for success, rejection, and no-mutation-on-error.

Example skeleton:

```python
@dataclass
class RenameUnit(Command):
    unit_id: int = 0
    name: str = ""

    def apply(self, state):
        unit = _unit(state, self.unit_id, self.faction_id)
        if not self.name.strip():
            raise CommandError("Name cannot be empty")
        unit.custom_name = self.name.strip()
        return {"name": unit.custom_name}
```

If you add persisted fields, update `to_dict`/`from_dict` and write a save
migration (below).

## Extending the AI

The AI pipeline is:

```
BeliefMap.from_state -> roles -> goal scores -> production/research/diplomacy
                     -> per-unit movement/combat commands
```

- `ai/beliefs.py` builds the only legal view of the enemy. Add remembered data
  here if you need it; do not read hidden units/cities directly in the planner.
- `ai/roles.py` assigns strategic roles (settler, worker, explorer, defender,
  healer, retreat, escort, strike force).
- `ai/planner.py` scores goals and issues commands. Use `self._run(command)` so
  rejected commands are ignored safely.
- `ai/personalities.py` maps personality weights to utility scores.
- `ai/debug.py` and `state.ai_debug` feed the `--debug-ai` overlay.

When adding a behavior, ask: *would a human with this fog of war know that?* If
not, it belongs in `BeliefMap` as a sighting first.

## Balance changes

Put constants and formulas in `dominion/config.py`; avoid magic numbers in core
modules. Then measure with the harness:

```bash
python3 tools/balance.py --seeds 1,2,3 --turns 100 --out BALANCE.md
python3 tools/balance.py --json
```

The tool reports expansion curves, technology pace, economy, barbarian
pressure, combat volume, and outcome spread. It is deterministic for a given
seed and settings, so compare like with like.

Good knobs to start with:

- `CITY_CENTER_SCIENCE`, `CITY_SCIENCE_PER_POP`, `ERA_SCIENCE_MULTIPLIERS`
- `CITY_FOOD_BASE`, `CITY_FOOD_GROWTH_EXP`
- `MIN_CITY_DISTANCE`, `AI_SETTLER_TARGET_CITIES`
- `BARB_TILES_PER_CAMP`, `BARB_SPAWN_INTERVAL`, `BARB_MAX_PER_CAMP`
- `COMBAT_*`, `XP_*`
- `DIFFICULTY_SETTINGS` (AI yield/cost/combat only — never vision)

## Adding a UI screen or key

1. Add the action to `DEFAULT_MAIN` in `dominion/ui/keymap.py` and give it a
   label in `ACTION_LABELS`; the help screen is generated from this table.
2. Route it in `DominionUI._handle_map`.
3. Add a mode-specific draw function in `ui/menus.py` or `ui/panels.py`.
4. Add a handler method in `ui/screen.py`; always catch `CommandError` and put
   the message in `self.message`.
5. Keep the layout within `config.MIN_TERM_COLS` × `config.MIN_TERM_ROWS`, or
   degrade gracefully.
6. Add a headless smoke test using a fake `stdscr`.

Avoid letter conflicts: movement is cardinal only (`h`, `j`, `k`, `l`, arrows),
while `y`, `u`, `b`, and `n` are reserved for actions. `H` (capital) heals.

## Save format and migrations

`GameState.to_dict()` is the save schema. It is pure JSON: no tuples as keys,
no sets, no runtime caches. Runtime helpers (`content`, `bus`, `path_cache`,
`ai_debug`, `vision_dirty`) are explicitly excluded.

To change the schema:

1. Bump `config.SAVE_VERSION`.
2. Add a migration function `_migrate_vN_to_vN+1(data) -> data` in
   `core/save.py`.
3. Register it in `MIGRATIONS`.
4. Add defaults for every new field in the new migration.
5. Add a fixture-based test in `tests/test_save.py`.
6. Keep `tests/test_determinism.py` golden hashes in sync if the serialized
   shape intentionally changes.

Saves are written atomically. Preserve that property: never write directly to
the target path.

## Testing checklist for a change

- `python3 -m compileall -q dominion`
- `python3 -m pytest -q`
- `python3 -m dominion --check`
- `python3 -m dominion --simulate 40 --map-size small --json`
- For UI work: a real terminal smoke test or a fake-`stdscr` test
- For balance work: rerun `tools/balance.py` with fixed seeds and update
  `BALANCE.md`

## Style notes

- Python 3.11+ type hints, `from __future__ import annotations` at the top.
- Dataclasses for state; pure functions for rules.
- Prefer small, explicit helpers over clever abstractions.
- Log player-visible events through `state.add_log(...)`.
- Keep the core import graph acyclic and curses-free.
- Match the existing naming and formatting; run `compileall` before finishing.
