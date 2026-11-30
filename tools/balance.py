#!/usr/bin/env python3
"""Headless balance harness for Dominion.

Runs a batch of deterministic simulations (no curses, no human player),
collects expansion / technology / economy / combat statistics, and emits a
Markdown report suitable for ``BALANCE.md``.  Standard library only.

Usage:
    python3 tools/balance.py
    python3 tools/balance.py --seeds 1,2,3 --turns 150 --map-size small
    python3 tools/balance.py --json
    python3 tools/balance.py --out BALANCE.md
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dominion import config  # noqa: E402
from dominion.core.game import Game, create_game  # noqa: E402
from dominion.core.score import faction_score  # noqa: E402

CHECKPOINTS = (25, 50, 100, 200, 300)


@dataclass
class RunResult:
    seed: int
    rounds: int
    turn: int
    game_over: bool
    winner: str | None
    victory_type: str | None
    cities: dict[str, int]
    units: dict[str, int]
    techs: dict[str, int]
    gold: dict[str, int]
    scores: dict[str, int]
    alive: dict[str, bool]
    barb_units: int
    barb_camps: int
    attacks: int
    city_captures: int
    checkpoints: dict[int, dict[str, tuple[int, int, int]]]


def run_one(seed: int, turns: int, map_size: str, map_type: str,
            num_ais: int, difficulty: str) -> RunResult:
    state = create_game(seed=seed, map_size=map_size, map_type=map_type,
                        num_ais=num_ais, difficulty=difficulty,
                        human_faction=None, max_turns=max(turns, config.DEFAULT_TURN_LIMIT))
    game = Game(state, autosave=False)
    checkpoints: dict[int, dict[str, tuple[int, int, int]]] = {}
    for _ in range(turns):
        if state.game_over:
            break
        game.run_round()
        if state.turn in CHECKPOINTS:
            checkpoints[state.turn] = {
                fid: (len(state.faction_cities(fid)),
                      len(state.faction_units(fid)),
                      len(state.factions[fid].techs))
                for fid in state.turn_order if fid in state.factions
            }
    known = [fid for fid in state.turn_order if fid in state.factions]
    attacks = sum(1 for c in state.command_log if c.get("type") == "Attack")
    captures = sum(1 for c in state.command_log
                   if c.get("type") == "Attack" and c.get("result", {}).get("city_captured"))
    return RunResult(
        seed=seed,
        rounds=min(turns, state.turn - 1),
        turn=state.turn,
        game_over=state.game_over,
        winner=state.winner,
        victory_type=state.victory_type,
        cities={fid: len(state.faction_cities(fid)) for fid in known},
        units={fid: len(state.faction_units(fid)) for fid in known},
        techs={fid: len(state.factions[fid].techs) for fid in known},
        gold={fid: state.factions[fid].gold for fid in known},
        scores={fid: faction_score(state, state.factions[fid]) for fid in known},
        alive={fid: state.factions[fid].alive for fid in known},
        barb_units=len(state.faction_units("barbarians")),
        barb_camps=len(state.barb_camps),
        attacks=attacks,
        city_captures=captures,
        checkpoints=checkpoints,
    )


def _mean(values):
    return round(statistics.fmean(values), 2) if values else 0.0


def summarise(results: list[RunResult]) -> dict:
    all_factions = sorted({fid for r in results for fid in r.cities})
    summary = {
        "runs": len(results),
        "seed_range": [results[0].seed, results[-1].seed] if results else [],
        "win_types": {},
        "factions": {},
        "barb_units": _mean([r.barb_units for r in results]),
        "barb_camps": _mean([r.barb_camps for r in results]),
        "attacks": _mean([r.attacks for r in results]),
        "city_captures": _mean([r.city_captures for r in results]),
        "checkpoints": {},
    }
    for r in results:
        if r.game_over:
            summary["win_types"][r.victory_type or "none"] = \
                summary["win_types"].get(r.victory_type or "none", 0) + 1
    for fid in all_factions:
        rows = [r for r in results if fid in r.cities]
        summary["factions"][fid] = {
            "cities": _mean([r.cities[fid] for r in rows]),
            "units": _mean([r.units[fid] for r in rows]),
            "techs": _mean([r.techs[fid] for r in rows]),
            "gold": _mean([r.gold[fid] for r in rows]),
            "score": _mean([r.scores[fid] for r in rows]),
            "survival": round(sum(1 for r in rows if r.alive[fid]) / len(rows), 2),
        }
    checkpoint_turns = sorted({t for r in results for t in r.checkpoints})
    for turn in checkpoint_turns:
        per_faction = {}
        for fid in all_factions:
            snapshots = [r.checkpoints[turn][fid] for r in results
                         if turn in r.checkpoints and fid in r.checkpoints[turn]]
            if not snapshots:
                continue
            per_faction[fid] = {
                "cities": _mean([s[0] for s in snapshots]),
                "units": _mean([s[1] for s in snapshots]),
                "techs": _mean([s[2] for s in snapshots]),
            }
        summary["checkpoints"][str(turn)] = per_faction
    scores = [s for r in results for s in r.scores.values()]
    if scores:
        summary["score_spread"] = round(max(scores) - min(scores), 1)
        summary["score_ratio"] = round(max(scores) / max(1, statistics.median(scores)), 2)
    return summary


def signals(summary: dict, turns: int) -> list[str]:
    out: list[str] = []
    factions = summary["factions"]
    if not factions:
        return ["No factions were simulated."]
    avg_techs = _mean([f["techs"] for f in factions.values()])
    avg_cities = _mean([f["cities"] for f in factions.values()])
    if turns >= 100 and avg_techs < 8:
        out.append(f"Tech pace is low ({avg_techs:.1f} techs at turn {turns}).")
    else:
        out.append(f"Tech pace is healthy ({avg_techs:.1f} techs at turn {turns}).")
    if avg_cities < 2:
        out.append("Expansion is too slow; AI factions are not planting enough cities.")
    else:
        out.append(f"Expansion looks reasonable ({avg_cities:.1f} cities per faction).")
    if summary.get("score_ratio", 0) > 2.0:
        out.append("Score spread suggests a runaway leader; consider catch-up mechanics.")
    else:
        out.append("Scores are competitive across factions.")
    if summary["barb_camps"] > 12:
        out.append("Barbarian camp density is high.")
    else:
        out.append("Barbarian pressure is within the intended band.")
    if summary["attacks"] == 0:
        out.append("No attacks occurred; combat may never trigger.")
    else:
        out.append(f"Combat is active ({summary['attacks']:.1f} attacks per run).")
    return out


def to_markdown(summary: dict, turns: int, map_size: str, map_type: str,
                difficulty: str, command: str) -> str:
    lines = [
        "# Dominion balance report",
        "",
        f"Generated by `tools/balance.py`. Settings: **{map_size} {map_type}**, "
        f"**{turns} rounds**, difficulty **{difficulty}**, "
        f"**{summary['runs']} seeds** ({summary['seed_range'][0]}–{summary['seed_range'][1]}).",
        "",
        "```",
        command,
        "```",
        "",
        "## Outcomes",
        "",
    ]
    if summary["win_types"]:
        for kind, count in sorted(summary["win_types"].items()):
            lines.append(f"- {kind}: {count}/{summary['runs']} runs")
    else:
        lines.append("- No run reached a victory condition within the horizon.")
    lines += [
        "",
        "## Faction averages at horizon",
        "",
        "| Faction | Cities | Units | Techs | Gold | Score | Survival |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for fid, f in summary["factions"].items():
        lines.append(f"| {fid} | {f['cities']} | {f['units']} | {f['techs']} | "
                     f"{f['gold']} | {f['score']} | {f['survival']:.2f} |")
    lines += [
        "",
        "## Expansion curve (averages)",
        "",
        "| Turn | " + " | ".join(summary["factions"]) + " |",
        "|---:|" + "|".join("---:" for _ in summary["factions"]) + "|",
    ]
    for turn, per_faction in summary["checkpoints"].items():
        cells = []
        for fid in summary["factions"]:
            f = per_faction.get(fid)
            cells.append(f"{f['cities']}c/{f['techs']}t" if f else "—")
        lines.append(f"| {turn} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "## Pressure & combat",
        "",
        f"- Barbarian units at horizon: {summary['barb_units']}",
        f"- Barbarian camps at horizon: {summary['barb_camps']}",
        f"- Attacks per run: {summary['attacks']}",
        f"- City captures per run: {summary['city_captures']}",
        "",
        "## Balance signals",
        "",
    ]
    for signal in signals(summary, turns):
        lines.append(f"- {signal}")
    lines += [
        "",
        "## Reading this report",
        "",
        "Balance constants live in `dominion/config.py`; content costs and effects live in",
        "`dominion/data/*.json`. Change one axis at a time, rerun this harness with the same",
        "seeds, and compare the curves above.",
        "",
    ]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", default="1,2,3",
                        help="Comma-separated seeds (default: 1,2,3)")
    parser.add_argument("--turns", type=int, default=100,
                        help="Rounds per simulation (default: 100)")
    parser.add_argument("--map-size", choices=tuple(config.MAP_SIZES), default="small")
    parser.add_argument("--map-type", choices=("pangaea", "continents", "islands"),
                        default="continents")
    parser.add_argument("--difficulty", choices=tuple(config.DIFFICULTY_SETTINGS),
                        default="normal")
    parser.add_argument("--ais", type=int, default=3,
                        help="Number of AI factions (default: 3)")
    parser.add_argument("--json", action="store_true", help="Print JSON instead of Markdown")
    parser.add_argument("--out", metavar="PATH", help="Write the report to PATH")
    parser.add_argument("--quiet", action="store_true", help="Suppress progress output")
    args = parser.parse_args(argv)

    seeds = [int(s.strip()) for s in args.seeds.split(",") if s.strip()]
    if not seeds:
        parser.error("at least one seed is required")
    results = []
    for i, seed in enumerate(seeds, 1):
        if not args.quiet:
            print(f"[{i}/{len(seeds)}] seed {seed} ...", file=sys.stderr)
        results.append(run_one(seed, args.turns, args.map_size, args.map_type,
                               args.ais, args.difficulty))
    summary = summarise(results)
    if args.json:
        print(json.dumps(summary, indent=2, sort_keys=True))
        return 0
    command = ("python3 tools/balance.py --seeds " + args.seeds
               + f" --turns {args.turns} --map-size {args.map_size}"
               + f" --map-type {args.map_type} --difficulty {args.difficulty}"
               + f" --ais {args.ais}")
    report = to_markdown(summary, args.turns, args.map_size, args.map_type,
                         args.difficulty, command)
    if args.out:
        path = Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(report, encoding="utf-8")
        if not args.quiet:
            print(f"Wrote {path}", file=sys.stderr)
    else:
        print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
