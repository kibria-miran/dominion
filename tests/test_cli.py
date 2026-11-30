"""CLI argument parsing, headless modes, and error reporting."""

from __future__ import annotations

import json

import pytest

from dominion import config
from dominion.cli import _resolve_save, build_parser, main, write_crash_report
from dominion.core.save import save_game
from dominion.core.game import create_game


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert config.VERSION in capsys.readouterr().out


def test_check_json(capsys):
    assert main(["--check", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["units"] > 0
    assert payload["techs"] > 0
    for key in ("units", "buildings", "techs", "events", "wonders"):
        assert key in payload


def test_simulate_json(capsys):
    assert main(["--simulate", "5", "--map-size", "tiny", "--seed", "3",
                 "--json", "--no-autosave"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["seed"] == 3
    assert payload["rounds"] == 5
    assert payload["cities"] >= 2
    assert "factions" in payload and "scoreboard" in payload


def test_simulate_save_round_trip(tmp_path, capsys):
    target = tmp_path / "sim.json"
    assert main(["--simulate", "3", "--map-size", "tiny", "--seed", "4",
                 "--save", str(target), "--json"]) == 0
    assert target.exists()
    capsys.readouterr()  # discard the first simulation report
    assert main(["--load", str(target), "--simulate", "2", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["rounds"] >= 1


def test_list_saves_reports_saved_file(tmp_path, capsys):
    state = create_game(seed=5, map_size="tiny", num_ais=1,
                        human_faction="aurelia", max_turns=20)
    path = config.get_saves_dir() / "slot-one.json"
    save_game(state, path)
    assert main(["--list-saves", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    names = {row["name"] for row in rows}
    assert "slot-one" in names


def test_missing_load_returns_error(capsys):
    code = main(["--load", "definitely-does-not-exist", "--simulate", "1"])
    assert code == 1
    assert "dominion:" in capsys.readouterr().err


def test_resolve_save_prefers_existing_xdg_save(tmp_path):
    state = create_game(seed=6, map_size="tiny", num_ais=1,
                        human_faction="aurelia", max_turns=20)
    path = config.get_saves_dir() / "named.json"
    save_game(state, path)
    assert _resolve_save("named").resolve() == path.resolve()


def test_crash_report_contains_traceback_and_context():
    try:
        raise RuntimeError("boom")
    except RuntimeError as exc:
        path = write_crash_report(exc, {"seed": 42})
    text = path.read_text()
    assert "Dominion" in text
    assert "RuntimeError: boom" in text
    assert '"seed": 42' in text


def test_parser_defaults_are_valid():
    args = build_parser().parse_args([])
    assert args.map_size in config.MAP_SIZES
    assert args.difficulty in config.DIFFICULTY_SETTINGS
    assert args.seed == 42
    assert args.turns == config.DEFAULT_TURN_LIMIT
