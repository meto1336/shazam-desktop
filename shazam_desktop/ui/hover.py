"""Hover highlights driven by the real cursor position.

Qt's enter and leave events are not dependable here: when a mouse release gets lost (a native
window drag, a popup), Qt keeps routing every move to the widget that was pressed and no button
hears about the mouse again. A tracker that looks at the cursor cannot get stuck that way.
"""

from __future__ import annotations

import sys

from PySide6.QtCore import QEasingCurve, QObject, QPoint, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QCursor, QHideEvent
from PySide6.QtWidgets import QAbstractButton, QApplication, QWidget

HOVER_IN_MS = 120
HOVER_OUT_MS = 180
_POLL_MS = 25


def faded(color: QColor, amount: float) -> QColor:
    """``color`` with its alpha scaled by ``amount`` (0..1)."""
    result = QColor(color)
    result.setAlphaF(color.alphaF() * max(0.0, min(1.0, amount)))
    return result


def blend(start: QColor, end: QColor, amount: float) -> QColor:
    """Linear mix of two colors, alpha included."""

    def mix(a: int, b: int) -> int:
        return round(a + (b - a) * amount)

    return QColor(
        mix(start.red(), end.red()),
        mix(start.green(), end.green()),
        mix(start.blue(), end.blue()),
        mix(start.alpha(), end.alpha()),
    )


class HoverButton(QAbstractButton):
    """Button whose :attr:`hover` eases between 0 and 1; a :class:`HoverTracker` drives it."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._hover = 0.0
        self._hovered = False
        self._hover_animation = QVariantAnimation(self)
        self._hover_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_animation.valueChanged.connect(self._on_hover)

    @property
    def hover(self) -> float:
        return self._hover

    def set_hovered(self, hovered: bool) -> None:
        if hovered == self._hovered:
            return
        self._hovered = hovered
        self._hover_animation.stop()
        self._hover_animation.setStartValue(self._hover)
        self._hover_animation.setEndValue(1.0 if hovered else 0.0)
        self._hover_animation.setDuration(HOVER_IN_MS if hovered else HOVER_OUT_MS)
        self._hover_animation.start()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        animation = getattr(self, "_hover_animation", None)
        if animation is None:  # hidden while Python is tearing the widget down
            return
        animation.stop()
        self._hovered = False
        self._hover = 0.0

    def _on_hover(self, value: object) -> None:
        self._hover = float(value)  # type: ignore[arg-type]
        self.update()


class HoverTracker(QObject):
    """While its window is shown, highlights the one button the cursor is on."""

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self._window = window
        self._timer = QTimer(self)
        self._timer.setInterval(_POLL_MS)
        self._timer.timeout.connect(self.refresh)

    def start(self) -> None:
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def refresh(self) -> None:
        target = self._button_at(QCursor.pos())
        for button in self._window.findChildren(HoverButton):
            button.set_hovered(button is target)

    def _button_at(self, position: QPoint) -> HoverButton | None:
        if self._window.isMinimized() or not self._window_is_under(position):
            return None
        local = self._window.mapFromGlobal(position)
        widget = self._window.childAt(local)
        if isinstance(widget, HoverButton) and widget.hitButton(
            widget.mapFrom(self._window, local)
        ):
            return widget
        return None

    def _window_is_under(self, position: QPoint) -> bool:
        """Whether a click at the cursor would reach this window, not a menu or another app."""
        if sys.platform == "win32" and QApplication.platformName() == "windows":
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            user32.WindowFromPoint.argtypes = [wintypes.POINT]
            user32.WindowFromPoint.restype = wintypes.HWND
            point = wintypes.POINT()
            if not user32.GetCursorPos(ctypes.byref(point)):
                return False
            return bool(user32.WindowFromPoint(point) == int(self._window.winId()))
        widget = QApplication.widgetAt(position)
        return widget is not None and widget.window() is self._window
