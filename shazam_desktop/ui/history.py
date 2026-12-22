"""History page: the last recognized songs; clicking one copies it."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QFont,
    QFontMetrics,
    QGuiApplication,
    QHideEvent,
    QPainter,
    QPaintEvent,
    QResizeEvent,
)
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget

from shazam_desktop.recognition.models import Track
from shazam_desktop.ui.buttons import TextButton
from shazam_desktop.ui.hover import HoverButton, faded
from shazam_desktop.ui.icons import Icon, paint_icon
from shazam_desktop.ui.theme import Theme, system_font

ROW_HEIGHT = 46
_COPIED_MS = 1200
_CONFIRM_MS = 3000
_FOOTER_HEIGHT = 40
_CLEAR = "Clear history"
_CONFIRM = "Click again to clear"


class HistoryRow(HoverButton):
    def __init__(self, track: Track, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme = theme
        self._title = track.title or "Unknown title"
        self._artist = track.artist or "Unknown artist"
        self.setFixedHeight(ROW_HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip(f"Copy: {self.copy_text}")
        self._reset = QTimer(self)
        self._reset.setSingleShot(True)
        self._reset.setInterval(_COPIED_MS)
        self._reset.timeout.connect(self.update)
        self.clicked.connect(self._copy)

    @property
    def copy_text(self) -> str:
        return f"{self._artist} - {self._title}"

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self.copy_text)
        self._reset.start()
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        hovered = faded(self._theme.hover, self.hover)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._theme.pressed if self.isDown() else hovered)
        painter.drawRoundedRect(QRectF(self.rect()), 10, 10)

        width = self.width() - 44
        for text, weight, color, top in (
            (self._title, QFont.Weight.DemiBold, self._theme.text, 4),
            (self._artist, QFont.Weight.Normal, self._theme.text_secondary, 23),
        ):
            font = system_font(weight)
            painter.setFont(font)
            painter.setPen(color)
            elided = QFontMetrics(font).elidedText(text, Qt.TextElideMode.ElideRight, width)
            painter.drawText(QRectF(10, top, width, 19), Qt.AlignmentFlag.AlignVCenter, elided)

        copied = self._reset.isActive()
        glyph = QRectF(self.width() - 24, (ROW_HEIGHT - 14) / 2, 14, 14)
        color = self._theme.success if copied else self._theme.text_secondary
        paint_icon(painter, Icon.CHECK if copied else Icon.COPY, glyph, color)


class HistoryView(QScrollArea):
    clear_requested = Signal()

    def __init__(self, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme = theme
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setAutoFillBackground(False)

        content = QWidget()
        self._layout = QVBoxLayout(content)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(2)
        self._empty = QLabel("No songs yet")
        self._empty.setFont(system_font())
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._layout.addWidget(self._empty)
        self._layout.addStretch()
        self.setWidget(content)
        content.setAutoFillBackground(False)
        self._rows: list[HistoryRow] = []
        self.setViewportMargins(0, 0, 0, _FOOTER_HEIGHT)
        self._clear = TextButton(_CLEAR, theme, self)
        self._clear.hide()
        self._clear.clicked.connect(self._on_clear)
        self._confirm = QTimer(self)
        self._confirm.setSingleShot(True)
        self._confirm.setInterval(_CONFIRM_MS)
        self._confirm.timeout.connect(self._disarm)
        self.set_theme(theme)

    @property
    def rows(self) -> list[HistoryRow]:
        return list(self._rows)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        palette = self._empty.palette()
        palette.setColor(self._empty.foregroundRole(), theme.text_secondary)
        self._empty.setPalette(palette)
        handle = theme.text_secondary
        self.verticalScrollBar().setStyleSheet(
            "QScrollBar:vertical { background: transparent; width: 6px; }"
            "QScrollBar::handle:vertical { border-radius: 3px; min-height: 24px;"
            f" background: rgba({handle.red()}, {handle.green()}, {handle.blue()}, 90); }}"
            "QScrollBar::add-line, QScrollBar::sub-line { height: 0; }"
            "QScrollBar::add-page, QScrollBar::sub-page { background: none; }"
        )
        for row in self._rows:
            row.set_theme(theme)
        self._clear.set_theme(theme)

    @property
    def clear_button(self) -> TextButton:
        return self._clear

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._place_clear()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._disarm()

    def _place_clear(self) -> None:
        size = self._clear.sizeHint()
        self._clear.setGeometry(
            (self.width() - size.width()) // 2,
            self.height() - size.height() - 2,
            size.width(),
            size.height(),
        )

    def _on_clear(self) -> None:
        # Two clicks, so that one stray click does not wipe the list.
        if not self._confirm.isActive():
            self._confirm.start()
            self._set_clear_text(_CONFIRM)
            return
        self._disarm()
        self.clear_requested.emit()

    def _disarm(self) -> None:
        self._confirm.stop()
        self._set_clear_text(_CLEAR)

    def _set_clear_text(self, text: str) -> None:
        self._clear.setText(text)
        self._place_clear()
        self._clear.update()

    def set_tracks(self, tracks: Sequence[Track]) -> None:
        for row in self._rows:
            row.hide()
            row.deleteLater()
        self._rows = [HistoryRow(track, self._theme) for track in tracks]
        for index, row in enumerate(self._rows):
            self._layout.insertWidget(index, row)
        self._empty.setVisible(not self._rows)
        self._disarm()
        self._clear.setVisible(bool(self._rows))
        self.verticalScrollBar().setValue(0)
