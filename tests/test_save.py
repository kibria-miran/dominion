"""Save round-trips, version migration, atomic writes, and settings."""

from __future__ import annotations

import json

import pytest

from dominion import config
from dominion.core.game import Game, create_game
from dominion.core.hashing import hash_state
from dominion.core.save import (
    DEFAULT_SETTINGS,
    SaveError,
    SaveVersionError,
    autosave_path,
    load_game,
    load_settings,
    migrate_save_data,
    save_game,
    save_settings,
    validate_settings,
)


def _small_state():
    return create_game(seed=314, map_size="tiny", num_ais=2,
                       human_faction="aurelia", max_turns=40)


def test_state_dict_round_trip_preserves_hash(tmp_path):
    state = _small_state()
    Game(state, autosave=False).run_round()
    path = tmp_path / "game.json"
    save_game(state, path)
    loaded = load_game(path)
    assert loaded.to_dict() == state.to_dict()
    assert hash_state(loaded) == hash_state(state)


def test_save_is_atomic_and_leaves_no_temp_file(tmp_path):
    state = _small_state()
    path = tmp_path / "nested" / "game.json"
    save_game(state, path)
    assert path.exists()
    assert not list(path.parent.glob("*.tmp"))
    data = json.loads(path.read_text())
    assert data["save_version"] == config.SAVE_VERSION


def test_missing_save_raises(tmp_path):
    with pytest.raises(SaveError, match="not found"):
        load_game(tmp_path / "absent.json")


def test_corrupt_save_raises(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{not json")
    with pytest.raises(SaveError):
        load_game(path)


def test_non_object_root_raises(tmp_path):
    path = tmp_path / "list.json"
    path.write_text("[1, 2, 3]")
    with pytest.raises(SaveError, match="root must be JSON object"):
        load_game(path)


def test_v1_fixture_migrates_to_current(tmp_path):
    state = _small_state()
    data = state.to_dict()
    data["save_version"] = 1
    # Strip fields introduced by later migrations.
    for unit in data["units"].values():
        for key in ("promotions", "fortified_turns", "sentry", "embarked",
                    "ranged_attacked_this_turn", "goto_target", "worker_task",
                    "worker_turns_left", "created_turn", "ai_role",
                    "promotion_choices"):
            unit.pop(key, None)
    for city in data["cities"].values():
        for key in ("wonders", "production_overflow", "manual_tiles",
                    "rush_buys_this_turn", "attacked_this_turn", "happiness",
                    "founded_turn"):
            city.pop(key, None)
    for faction in data["factions"].values():
        for key in ("border_glyph", "war_weariness", "kills",
                    "science_project_done", "city_name_idx",
                    "culture_total", "culture_per_turn"):
            faction.pop(key, None)
    data.pop("score_history", None)
    data.pop("pending_event", None)

    migrated = migrate_save_data(data)
    assert migrated["save_version"] == config.SAVE_VERSION
    path = tmp_path / "v1.json"
    path.write_text(json.dumps(migrated))
    loaded = load_game(path)
    assert loaded.turn == state.turn
    assert loaded.cities.keys() == state.cities.keys()
    for unit in loaded.units.values():
        assert unit.promotion_choices == []


def test_future_version_is_rejected():
    with pytest.raises(SaveVersionError):
        migrate_save_data({"save_version": config.SAVE_VERSION + 1})


def test_zero_version_is_rejected():
    with pytest.raises(SaveVersionError):
        migrate_save_data({"save_version": 0})


def test_autosave_path_uses_xdg_saves_dir():
    path = autosave_path("autosave")
    assert path.name == "autosave.json"
    assert path.parent == config.get_saves_dir()


def test_settings_validation_drops_unknown_and_bad_types():
    settings = validate_settings({
        "color_mode": "mono",
        "autosave_interval": -3,
        "confirm_quit": "yes",
        "keybindings": {"x": "attack"},
        "not_a_setting": 1,
    })
    assert settings["color_mode"] == "mono"
    assert settings["autosave_interval"] == DEFAULT_SETTINGS["autosave_interval"]
    assert settings["confirm_quit"] is True
    assert settings["keybindings"] == {"x": "attack"}
    assert "not_a_setting" not in settings


def test_settings_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    save_settings({**DEFAULT_SETTINGS, "color_mode": "colorblind"}, path)
    loaded = load_settings(path)
    assert loaded["color_mode"] == "colorblind"
    assert loaded["autosave_interval"] == DEFAULT_SETTINGS["autosave_interval"]


def test_broken_settings_fall_back_to_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("not json")
    assert load_settings(path) == DEFAULT_SETTINGS
