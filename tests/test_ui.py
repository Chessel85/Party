import os

import pytest

pygame = pytest.importorskip("pygame")

from party.config import load_config  # noqa: E402
from party.ui.app import run  # noqa: E402


def test_ui_runs_headless(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    run(load_config("sample_config.toml"), seed=1, windowed=True, max_frames=60)
