"""Glass-friendly controls: no opaque fills, only hairlines and translucent hover states."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPaintEvent,
)
from PySide6.QtWidgets import QAbstractButton, QWidget

from shazam_desktop.ui.icons import Icon, paint_icon
from shazam_desktop.ui.theme import Theme, system_font

_BRAND_START = "#2f8fff"
_BRAND_END = "#8f5bff"
_CLOSE_RED = "#e5484d"


class RoundButton(QAbstractButton):
    """Circular primary control: a gradient disc with a halo while active."""

    def __init__(self, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme = theme
        self._icon = Icon.MIC
        self._active = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def set_glyph(self, icon: Icon, *, active: bool) -> None:
        self._icon = icon
        self._active = active
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect())
        inset = bounds.width() * 0.08
        disc = bounds.adjusted(inset, inset, -inset, -inset)
        painter.setPen(Qt.PenStyle.NoPen)

        if self._active or self.underMouse():
            halo = QColor(_BRAND_END)
            halo.setAlphaF(0.28 if self._active else 0.18)
            painter.setBrush(halo)
            painter.drawEllipse(bounds)

        gradient = QLinearGradient(disc.topLeft(), disc.bottomRight())
        gradient.setColorAt(0.0, QColor(_BRAND_START))
        gradient.setColorAt(1.0, QColor(_BRAND_END))
        painter.setBrush(gradient)
        painter.drawEllipse(disc)
        if self.isDown():
            painter.setBrush(QColor(0, 0, 0, 50))
            painter.drawEllipse(disc)

        side = disc.width() * 0.46
        glyph = QRectF(0, 0, side, side)
        glyph.moveCenter(disc.center())
        paint_icon(painter, self._icon, glyph, QColor("white"))


class WindowButton(QAbstractButton):
    """Title-bar control (minimize or close)."""

    SIZE = 28

    def __init__(self, icon: Icon, label: str, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme = theme
        self._icon = icon
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setToolTip(label)
        self.setAccessibleName(label)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        hot = self.underMouse() or self.isDown()
        color = self._theme.text_secondary
        if hot:
            closing = self._icon is Icon.CLOSE
            fill = QColor(_CLOSE_RED) if closing else self._theme.hover
            color = QColor("white") if closing else self._theme.text
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(QRectF(self.rect()), 8, 8)
        glyph = QRectF(0, 0, 14, 14)
        glyph.moveCenter(QRectF(self.rect()).center())
        paint_icon(painter, self._icon, glyph, color)


class TextButton(QAbstractButton):
    """Capsule action with an accent hairline, e.g. "Try again"."""

    HEIGHT = 32

    def __init__(self, text: str, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme = theme
        self.setText(text)
        self.setFont(system_font(QFont.Weight.Medium))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(QFontMetrics(self.font()).horizontalAdvance(self.text()) + 32, self.HEIGHT)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
        accent = self._theme.accent
        if self.isDown() or self.underMouse():
            fill = accent.toRgb()
            fill.setAlphaF(0.22 if self.isDown() else 0.12)
            painter.setBrush(fill)
        else:
            painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(accent)
        pen = painter.pen()
        pen.setWidthF(1.5)
        painter.setPen(pen)
        painter.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        painter.setFont(self.font())
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())


class SourceButton(QAbstractButton):
    """Source selector: current label plus a chevron; opens a menu."""

    HEIGHT = 32
    MAX_LABEL_WIDTH = 88
    _PAD = 12
    _CHEVRON = 12
    _GAP = 4

    def __init__(self, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme = theme
        self._label = ""
        self.setFont(system_font(QFont.Weight.Medium))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def set_label(self, label: str) -> None:
        self._label = label
        self.setToolTip(label)
        self.updateGeometry()
        self.update()

    def _elided(self) -> str:
        metrics = QFontMetrics(self.font())
        return metrics.elidedText(self._label, Qt.TextElideMode.ElideRight, self.MAX_LABEL_WIDTH)

    def sizeHint(self) -> QSize:
        text_width = QFontMetrics(self.font()).horizontalAdvance(self._elided())
        width = self._PAD + text_width + self._GAP + self._CHEVRON + self._PAD - 4
        return QSize(width, self.HEIGHT)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.isDown():
            painter.setBrush(self._theme.pressed)
        elif self.underMouse():
            painter.setBrush(self._theme.hover)
        else:
            painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(self.rect(), self.height() / 2, self.height() / 2)

        color = self._theme.text if self.underMouse() else self._theme.text_secondary
        painter.setPen(color)
        painter.setFont(self.font())
        text_rect = QRectF(
            self._PAD, 0, self.width() - self._PAD - self._CHEVRON - 8, self.height()
        )
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._elided(),
        )
        chevron = QRectF(0, 0, self._CHEVRON, self._CHEVRON)
        chevron.moveCenter(
            QRectF(
                self.width() - self._PAD - self._CHEVRON / 2 + 2, self.height() / 2, 0, 0
            ).topLeft()
        )
        paint_icon(painter, Icon.CHEVRON_DOWN, chevron, color)
