"""Settings page: each option is a row of mutually exclusive choices."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtGui import QFont, QPalette
from PySide6.QtWidgets import QButtonGroup, QLabel, QWidget

from shazam_desktop.settings.config import Settings
from shazam_desktop.ui.buttons import TabButton
from shazam_desktop.ui.theme import Theme, system_font

_OPTIONS: tuple[tuple[str, str, tuple[tuple[str, object], ...]], ...] = (
    ("theme", "Theme", (("System", "system"), ("Light", "light"), ("Dark", "dark"))),
    ("always_on_top", "Always on top", (("On", True), ("Off", False))),
    ("close_quits", "Close button", (("Hide to tray", False), ("Quit app", True))),
)
_ROW_HEIGHT = 76


class SettingsPage(QWidget):
    def __init__(
        self,
        theme: Theme,
        settings: Settings,
        change: Callable[[str, object], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._labels: list[QLabel] = []
        self.choices: dict[tuple[str, object], TabButton] = {}
        for row, (name, title, options) in enumerate(_OPTIONS):
            label = QLabel(title, self)
            label.setFont(system_font(QFont.Weight.DemiBold))
            label.setGeometry(8, row * _ROW_HEIGHT, 260, 24)
            self._labels.append(label)
            # One container per row keeps the choices exclusive within that row only.
            group = QWidget(self)
            group.setGeometry(0, row * _ROW_HEIGHT + 30, 300, 28)
            exclusive = QButtonGroup(group)
            x = 0
            for text, value in options:
                button = TabButton(text, theme, group)
                exclusive.addButton(button)
                button.setChecked(getattr(settings, name) == value)
                button.clicked.connect(lambda _=False, n=name, v=value: change(n, v))
                button.move(x, 0)
                x += button.width() + 6
                self.choices[name, value] = button
        self.set_theme(theme)

    def set_theme(self, theme: Theme) -> None:
        for label in self._labels:
            palette = label.palette()
            palette.setColor(QPalette.ColorRole.WindowText, theme.text)
            label.setPalette(palette)
        for button in self.choices.values():
            button.set_theme(theme)
