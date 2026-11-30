"""Shared pytest fixtures.

Every test runs with XDG data/config directories redirected into a temporary
folder so saves, settings, and crash logs never touch the real home directory.
"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def isolated_xdg(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg-data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg-config"))
    yield


@pytest.fixture(scope="session")
def content():
    from dominion.core.content import load_content
    return load_content()


@pytest.fixture
def tiny_state(content):
    from dominion.core.game import create_game
    return create_game(
        seed=1234, map_size="tiny", num_ais=2,
        human_faction="aurelia", max_turns=50, content=content,
    )


@pytest.fixture
def game(tiny_state):
    from dominion.core.game import Game
    return Game(tiny_state, autosave=False)
