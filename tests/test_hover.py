"""Hover follows the cursor itself, and dragging leaves the mouse usable."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QCursor, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from shazam_desktop.controller import Controller
from shazam_desktop.settings.config import SettingsStore
from shazam_desktop.ui.accessibility import SystemPreferences
from shazam_desktop.ui.window import MainWindow
from tests.fakes import FakeBackend, ScriptedRecognizer


@pytest.fixture
def window(qapp: Any, tmp_path: Path) -> MainWindow:
    controller = Controller(
        FakeBackend(), ScriptedRecognizer([]), SettingsStore(tmp_path / "config.json")
    )
    result = MainWindow(controller, preferences=SystemPreferences)
    result.present()
    return result


def centre(widget: QWidget) -> QPoint:
    return widget.mapToGlobal(widget.rect().center())


def test_exactly_the_button_under_the_cursor_is_highlighted(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    for target in (window._main, window._close_button, window._history_tab):
        position = centre(target)
        monkeypatch.setattr(QCursor, "pos", lambda position=position: position)
        QTest.qWait(400)
        assert target.hover == 1.0
        others = {window._main, window._close_button, window._history_tab} - {target}
        assert all(other.hover == 0.0 for other in others)
    window.hide()
    assert window._history_tab.hover == 0.0


def send_move(window: MainWindow, position: QPoint, button: Qt.MouseButton) -> None:
    local = QPointF(window.mapFromGlobal(position))
    event = QMouseEvent(
        QEvent.Type.MouseMove,
        local,
        QPointF(position),
        Qt.MouseButton.NoButton,
        button,
        Qt.KeyboardModifier.NoModifier,
    )
    QCoreApplication.sendEvent(window, event)


def test_dragging_moves_the_window_and_a_lost_release_does_not_stick(window: MainWindow) -> None:
    start = window.pos()
    grip = QPoint(60, 330)
    held = window.mapToGlobal(grip)
    QTest.mousePress(window, Qt.MouseButton.LeftButton, pos=grip)
    send_move(window, held + QPoint(30, 20), Qt.MouseButton.LeftButton)
    assert window.pos() == start + QPoint(30, 20)
    send_move(window, held + QPoint(90, 90), Qt.MouseButton.NoButton)
    assert window.pos() == start + QPoint(30, 20)
    QTest.mouseRelease(window, Qt.MouseButton.LeftButton, pos=grip)
