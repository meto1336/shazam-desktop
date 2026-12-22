"""Smoke test: the window follows the state graph and keeps its size; title-bar buttons work."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QPoint, Qt

from shazam_desktop.controller import Controller
from shazam_desktop.errors import ErrorKind
from shazam_desktop.settings.config import SettingsStore
from shazam_desktop.state import Phase, State
from shazam_desktop.ui.accessibility import SystemPreferences
from shazam_desktop.ui.buttons import TabButton, WindowButton
from shazam_desktop.ui.history import HistoryView
from shazam_desktop.ui.settings_page import SettingsPage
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


@pytest.mark.parametrize(
    "state",
    [
        State(Phase.IDLE),
        State(Phase.LISTENING),
        State(Phase.RESULT, track=TRACK),
        State(Phase.ERROR, error=ErrorKind.NO_MATCH),
    ],
)
@pytest.mark.parametrize("label", ["Minimize", "Close"])
def test_title_bar_buttons_are_not_covered(window: MainWindow, state: State, label: str) -> None:
    window.apply_state(state)
    target = button(window, label)
    centre = target.mapTo(window, target.rect().center())
    assert window.childAt(centre) is target


def test_history_tab_lists_songs_and_a_new_run_leaves_it(window: MainWindow) -> None:
    tabs = {tab.text(): tab for tab in window.findChildren(TabButton)}
    view = window.findChild(HistoryView)
    assert view is not None
    tabs["History"].click()
    assert view.isVisible()
    window.apply_state(State(Phase.LISTENING))
    assert not view.isVisible()
    assert tabs["Identify"].isChecked()


def test_settings_apply_at_once_and_are_saved(window: MainWindow, tmp_path: Path) -> None:
    page = window.findChild(SettingsPage)
    assert page is not None
    page.choices["theme", "dark"].click()
    page.choices["always_on_top", False].click()
    page.choices["close_quits", True].click()
    assert window._theme.dark
    assert not window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert window.isVisible()
    saved = SettingsStore(tmp_path / "config.json").load()
    assert (saved.theme, saved.always_on_top, saved.close_quits) == ("dark", False, True)
    page.choices["always_on_top", True].click()
    assert window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint


@pytest.mark.parametrize("start_tab", ["History", "Settings"])
def test_only_one_page_shows_when_a_run_starts_elsewhere(
    window: MainWindow, start_tab: str
) -> None:
    tabs = {tab.text(): tab for tab in window.findChildren(TabButton)}
    pages = (window._page, window._history_view, window._settings_page)

    def checked() -> list[str]:
        return [n for n in ("Identify", "History", "Settings") if tabs[n].isChecked()]

    tabs[start_tab].click()
    window.apply_state(State(Phase.LISTENING))
    assert checked() == ["Identify"]
    assert [page.isVisible() for page in pages] == [True, False, False]
    window.apply_state(State(Phase.RESULT, track=TRACK))
    for name in ("Settings", "History", "Identify"):
        tabs[name].click()
        assert checked() == [name]
        assert sum(page.isVisible() for page in pages) == 1


def test_clearing_the_history_takes_two_clicks(window: MainWindow) -> None:
    view = window.findChild(HistoryView)
    assert view is not None
    window._controller._history.add(TRACK)
    window._controller.history_changed.emit()
    {tab.text(): tab for tab in window.findChildren(TabButton)}["History"].click()
    assert view.clear_button.isVisible()
    view.clear_button.click()
    assert len(view.rows) == 1
    view.clear_button.click()
    assert view.rows == []
    assert window._controller.history == ()
    assert not view.clear_button.isVisible()


def test_source_menu_opens_centred_below_the_window(window: MainWindow) -> None:
    window.move(100, 50)  # leave room below, or Qt moves the popup to keep it on screen
    window._open_source_menu()
    menu = window._menu
    body = window._body
    below = body.mapToGlobal(QPoint(body.width() // 2, body.height()))
    assert abs(menu.geometry().center().x() - below.x()) <= 1
    assert menu.geometry().top() >= below.y()
    menu.close()
