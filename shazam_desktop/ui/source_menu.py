"""Source menu: Microphone, every input device, System Audio; built from what is found."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QAction, QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import QMenu, QStyleFactory, QWidget

from shazam_desktop.audio.sources import AudioSource, SourceKind
from shazam_desktop.controller import Controller
from shazam_desktop.ui.icons import Icon, paint_icon
from shazam_desktop.ui.theme import Theme, system_font

CHECK_SIZE = 14
CHECK_LEFT = 10
ITEM_CHROME = 64  # item padding, menu padding and border


class SourceMenu(QMenu):
    """Rebuilds itself from the live device list on :meth:`refresh`."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._controller = controller
        self.setToolTipsVisible(True)
        self._theme: Theme | None = None

    def set_theme(self, theme: Theme) -> None:
        """Draw as a rounded card in the app's colors instead of the platform menu.

        Only the in-window menu does this; the tray submenu stays native.
        """
        if self._theme is None:
            # The Windows 11 style adds its own square panel behind a styled menu.
            style = QStyleFactory.create("Fusion")
            style.setParent(self)
            self.setStyle(style)
        self._theme = theme
        # A translucent frameless popup, so nothing square shows behind the corners.
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setWindowFlag(Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFont(system_font())
        self.setStyleSheet(_style(theme))

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        if self._theme is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for action in self.actions():
            if action.isChecked():
                row = self.actionGeometry(action)
                top = row.center().y() - CHECK_SIZE / 2 + 0.5
                box = QRectF(row.left() + CHECK_LEFT, top, CHECK_SIZE, CHECK_SIZE)
                paint_icon(painter, Icon.CHECK, box, self._theme.accent)

    def refresh(self) -> None:
        self.clear()
        catalog = self._controller.sources()
        current = self._controller.source_key()

        microphones = catalog.microphones
        if microphones:
            self._add_source(microphones[0], current)
            if len(microphones) > 1:
                self.addSeparator()
                for source in microphones[1:]:
                    self._add_source(source, current)

        system = catalog.system
        if system is not None:
            self.addSeparator()
            self._add_source(system, current)
            if not system.available and system.hint:
                hint = self.addAction(system.hint)
                hint.setEnabled(False)
        self._fit_width()

    def _fit_width(self) -> None:
        # Qt sizes styled items without their left padding, which cuts long names off.
        if self._theme is None:
            return
        metrics = self.fontMetrics()
        widest = max((metrics.horizontalAdvance(a.text()) for a in self.actions()), default=0)
        self.setMinimumWidth(widest + ITEM_CHROME)

    def _add_source(self, source: AudioSource, current: str) -> QAction:
        action = self.addAction(source.label)
        action.setCheckable(True)
        action.setChecked(source.key == current)
        action.setEnabled(source.available)
        if source.hint:
            action.setToolTip(source.hint)
        elif source.kind is SourceKind.MICROPHONE:
            action.setToolTip(source.label)
        action.triggered.connect(lambda _checked=False, key=source.key: self._select(key))
        return action

    def _select(self, key: str) -> None:
        self._controller.select_source(key)


def _css(color: QColor) -> str:
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {color.alpha()})"


def _style(theme: Theme) -> str:
    return f"""
    QMenu {{
        background: {_css(theme.opaque_fill)};
        border: 1px solid {_css(theme.hairline)};
        border-radius: 12px;
        padding: 6px;
    }}
    QMenu::item {{
        color: {_css(theme.text)};
        background: transparent;
        border-radius: 6px;
        padding: 7px 18px 7px 32px;
    }}
    QMenu::item:selected {{ background: {_css(theme.hover)}; }}
    QMenu::item:disabled {{ color: {_css(theme.text_secondary)}; background: transparent; }}
    QMenu::indicator {{ width: 0px; height: 0px; }}
    QMenu::separator {{ height: 1px; margin: 5px 8px; background: {_css(theme.hairline)}; }}
    """
