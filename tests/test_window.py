"""Smoke test: the window follows the state graph and keeps its size; title-bar buttons work."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from shazam_desktop.controller import Controller
from shazam_desktop.errors import ErrorKind
from shazam_desktop.settings.config import SettingsStore
from shazam_desktop.state import Phase, State
from shazam_desktop.ui.accessibility import SystemPreferences
from shazam_desktop.ui.buttons import WindowButton
from shazam_desktop.ui.window import BODY_HEIGHT, BODY_WIDTH, MainWindow
from tests.fakes import TRACK, FakeBackend, ScriptedRecognizer


@pytest.fixture
def window(qapp: Any, tmp_path: Path) -> MainWindow:
    controller = Controller(
        FakeBackend(), ScriptedRecognizer([]), SettingsStore(tmp_path / "config.json")
    )
    result = MainWindow(controller, preferences=lambda: SystemPreferences(reduce_motion=True))
    result.present()
    return result


def body_size(window: MainWindow) -> tuple[int, int]:
    margin = (window.width() - BODY_WIDTH) // 2
    return BODY_WIDTH, window.height() - 2 * margin


@pytest.mark.parametrize(
    "state",
    [
        State(Phase.IDLE),
        State(Phase.LISTENING),
        State(Phase.RESULT, track=TRACK),
        *[State(Phase.ERROR, error=kind) for kind in ErrorKind],
    ],
)
def test_every_state_keeps_the_same_size(window: MainWindow, state: State) -> None:
    window.apply_state(state)
    assert body_size(window) == (BODY_WIDTH, BODY_HEIGHT)


def button(window: MainWindow, label: str) -> WindowButton:
    return next(b for b in window.findChildren(WindowButton) if b.toolTip() == label)


def test_minimize_button_minimizes_and_present_restores(window: MainWindow) -> None:
    button(window, "Minimize").click()
    assert window.isMinimized()
    window.present()
    assert not window.isMinimized()
    assert window.isVisible()


def test_close_button_hides_the_window(window: MainWindow) -> None:
    button(window, "Close").click()
    assert not window.isVisible()
    window.present()
    assert window.isVisible()
